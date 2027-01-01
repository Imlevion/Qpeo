package id.qpeo.local;

import android.app.ActivityManager;
import android.app.Presentation;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.PixelFormat;
import android.hardware.display.DisplayManager;
import android.hardware.display.VirtualDisplay;
import android.media.Image;
import android.media.ImageReader;
import android.net.Uri;
import android.os.*;
import android.util.Base64;
import android.view.*;
import android.webkit.*;
import org.json.*;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

/** Persistent project-only GPU-composited virtual display. No screen recording or device input. */
public final class LiveViewport {
    private static final String HOST="qpeo-viewport.invalid";
    private static final String CSP="default-src 'none'; script-src 'self' 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; media-src 'self' blob: data:; connect-src 'self'; worker-src 'self' blob:; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'";
    private static final Handler MAIN=new Handler(Looper.getMainLooper());
    private static final long LEASE_MS=180000;
    private static final String OBSERVE="(function(){const clipped=(s,n)=>String(s||'').slice(0,n);const r=e=>{const b=e.getBoundingClientRect();return [Math.round(b.x),Math.round(b.y),Math.round(b.width),Math.round(b.height)]};const all=Array.from(document.querySelectorAll('button,a,input,select,textarea,canvas,[role=button],[role=slider],[tabindex]'));return JSON.stringify({title:clipped(document.title,160),url:clipped(location.pathname,240),viewport:[innerWidth,innerHeight],scroll:[scrollX,scrollY],text:clipped(document.body?.innerText,1800),elements:all.slice(0,100).filter(e=>{const b=e.getBoundingClientRect();return b.width&&b.height&&b.bottom>0&&b.right>0&&b.top<innerHeight&&b.left<innerWidth}).slice(0,30).map(e=>({tag:e.tagName.toLowerCase(),id:clipped(e.id,80),role:clipped(e.getAttribute('role'),50),label:clipped(e.getAttribute('aria-label')||e.innerText||e.placeholder||e.title,100),rect:r(e),disabled:!!e.disabled})),canvas:Array.from(document.querySelectorAll('canvas')).slice(0,4).map(e=>({rect:r(e),pixels:[e.width,e.height]})),project_state:(()=>{try{const v=JSON.stringify(window.qpeoVisualState??null);return v&&v.length<=4000?JSON.parse(v):null}catch(e){return null}})()})})()";
    private static class Frame {
        final long seq,at;final String data;
        Frame(long seq,long at,String data){this.seq=seq;this.at=at;this.data=data;}
    }
    private static final class Session {
        final String id;final int revision,w,h;final Map<String,byte[]> files;final Map<String,File> assets;
        HandlerThread thread;ImageReader reader;VirtualDisplay display;Presentation presentation;WebView web;
        volatile int navigation;
        volatile boolean ready=false,closed=false;volatile Frame frame;volatile long captureAt=0,seq=0;
        long lastUse=SystemClock.elapsedRealtime(),stateAt=0,inputUntil=0;boolean exportPending=false;String exportJob="";JSONObject exportResult;File exportDir;String phase="starting",error="";JSONObject state;
        final ArrayDeque<String> logs=new ArrayDeque<>();
        Session(String id,int revision,int w,int h,Map<String,byte[]> files,Map<String,File> assets){this.id=id;this.revision=revision;this.w=w;this.h=h;this.files=files;this.assets=assets;}
    }
    private static volatile Session session;
    private static JSONObject obj(String key,Object value){return new JSONObject(Collections.singletonMap(key,value));}
    private static String err(String s){return obj("error",s).toString();}
    public static String request(Context context,String body){
        if(body==null||body.length()>6*1024*1024)return err("Viewport request too large");
        try{
            JSONObject q=new JSONObject(body);
            if(Looper.myLooper()==Looper.getMainLooper())return perform(context,q);
            FutureTask<String> f=new FutureTask<>(()->perform(context,q));MAIN.post(f);
            try{return f.get(8,TimeUnit.SECONDS);}catch(Exception e){f.cancel(false);return err("Viewport host did not respond");}
        }catch(Exception ex){return err("Invalid viewport request");}
    }
    private static String perform(Context c,JSONObject q){
        try{
            String id=q.getString("workspace"),op=q.getString("op");
            if(!id.matches("[a-f0-9]{32}"))return err("Invalid workspace");
            if(op.equals("open")){
                int w=q.optInt("width",720),h=q.optInt("height",480);
                if(w<320||w>900||h<320||h>900)return err("Viewport size must be 320–900 per axis");
                ActivityManager.MemoryInfo mem=new ActivityManager.MemoryInfo();c.getSystemService(ActivityManager.class).getMemoryInfo(mem);
                if(mem.lowMemory||mem.availMem<192L*1024*1024)return err("Not enough phone memory for viewport");
                if(Build.VERSION.SDK_INT>=29&&c.getSystemService(PowerManager.class).getCurrentThermalStatus()>=PowerManager.THERMAL_STATUS_SEVERE)return err("Phone too hot");
                JSONArray items=q.getJSONArray("files");if(items.length()>1000)return err("Too many viewport files");
                Map<String,byte[]> files=new HashMap<>();long total=0;
                for(int i=0;i<items.length();i++){JSONObject item=items.getJSONObject(i);String p=item.getString("path");if(!safe(p))return err("Invalid resource path");byte[] b=Base64.decode(item.getString("data"),Base64.DEFAULT);total+=b.length;if(total>4L*1024*1024)return err("Viewport snapshot exceeds 4 MiB");files.put(p,b);}
                String entry=q.getString("entry");if(!safe(entry)||!entry.toLowerCase(Locale.ROOT).endsWith(".html")||!files.containsKey(entry))return err("HTML entry not in snapshot");
                Map<String,File> assets=new HashMap<>();
                if(q.has("asset_root")){
                    File root=new File(q.getString("asset_root")).getCanonicalFile(),cache=c.getCacheDir().getCanonicalFile();
                    if(!root.getPath().startsWith(cache.getPath()+File.separator+"qpeo-viewport-assets-"))return err("Invalid asset cache");
                    JSONArray paths=q.getJSONArray("assets");long bytes=0;if(paths.length()>128)return err("Too many assets");
                    for(int i=0;i<paths.length();i++){
                        String p=paths.getString(i);if(!safe(p)||assetMime(p)==null)return err("Invalid asset path");
                        File f=new File(root,p).getCanonicalFile();if(!f.getPath().startsWith(root.getPath()+File.separator)||!f.isFile()||f.length()>16L*1024*1024)return err("Asset invalid");
                        bytes+=f.length();if(bytes>64L*1024*1024)return err("Asset budget reached");assets.put(p,f);
                    }
                }
                closeSession(session);
                Session s=new Session(id,q.getInt("revision"),w,h,Collections.unmodifiableMap(files),Collections.unmodifiableMap(assets));session=s;
                try{start(c.getApplicationContext(),s,entry);return status(s,false).toString();}
                catch(Exception e){closeSession(s);return err("Unable to create private virtual display: "+e.getClass().getSimpleName());}
            }
            Session s=session;
            if(s==null||!id.equals(s.id))return op.equals("close")||op.equals("status")?obj("phase","closed").toString():err("Open the viewport first");
            if(op.equals("close")){closeSession(s);return obj("phase","closed").toString();}
            if(q.optInt("revision",-1)!=s.revision){closeSession(s);return err("Source revision changed; reopen viewport to run current source");}
            s.lastUse=SystemClock.elapsedRealtime();
            if(op.equals("export")){
                if(!s.ready||s.web==null||s.exportPending)return err("Viewport not ready or export already active");
                JSONArray names=q.getJSONArray("outputs");if(names.length()<1||names.length()>8)return err("Invalid output list");
                String token=q.getString("job");if(!token.matches("[a-f0-9]{16}"))return err("Invalid export job");
                RuntimeArtifactIO.remove(s.exportDir);s.exportDir=null;s.exportPending=true;s.exportJob=token;s.exportResult=null;
                s.web.evaluateJavascript("window.__qpeoArtifactManifest ? window.__qpeoArtifactManifest("+names.toString()+") : null",raw->{
                    if(s.closed||!token.equals(s.exportJob))return;
                    try{
                        Object value=new JSONTokener(raw).nextValue();if(!(value instanceof String))throw new IOException("Missing requested artifact");
                        JSONArray manifest=new JSONArray((String)value);
                        RuntimeArtifactIO.collect(s.web.getContext(),s.web,manifest,names,"__qpeoArtifactChunk",()->!s.closed&&s.exportPending&&token.equals(s.exportJob),(dir,rows,error)->{
                            if(s.closed||!token.equals(s.exportJob)){RuntimeArtifactIO.remove(dir);return;}
                            s.exportPending=false;s.exportDir=dir;s.exportResult=error==null?obj("artifacts",rows):obj("error",error);
                        });
                    }catch(Exception e){s.exportPending=false;s.exportResult=obj("error","Requested artifact missing. Use stageArtifact from _qpeo/artifact.mjs.");}
                });
                return obj("pending",true).toString();
            }
            if(op.equals("export_poll")||op.equals("export_release")){
                if(!q.optString("job").equals(s.exportJob))return err("Unknown export job");
                if(op.equals("export_release")){
                    s.exportPending=false;s.exportJob="";s.exportResult=null;RuntimeArtifactIO.remove(s.exportDir);s.exportDir=null;return obj("released",true).toString();
                }
                return s.exportPending?obj("pending",true).toString():s.exportResult==null?err("No result"):s.exportResult.toString();
            }
            if(op.equals("status"))return status(s,false).toString();
            if(op.equals("observe"))return status(s,true).toString();
            if(!op.equals("input"))return err("Unknown viewport op");
            if(!s.ready||s.web==null)return err("Viewport is not ready");
            if(SystemClock.elapsedRealtime()<s.inputUntil)return err("Previous input still in progress; observe again");
            String action=q.getString("action");float x=(float)q.optDouble("x",-1),y=(float)q.optDouble("y",-1);
            if(action.equals("tap")||action.equals("swipe")){
                if(!inside(s,x,y))return err("Coordinates outside viewport");
                long now=SystemClock.uptimeMillis();
                touch(s,now,now,MotionEvent.ACTION_DOWN,x,y);
                if(action.equals("tap")){
                    // Allow Chromium to process DOWN before UP, even on a busy first frame.
                    s.inputUntil=SystemClock.elapsedRealtime()+48;
                    MAIN.postDelayed(()->{
                        if(session==s&&!s.closed)touch(s,now,SystemClock.uptimeMillis(),MotionEvent.ACTION_UP,x,y);
                    },48);
                }
                else {
                    float ex=(float)q.optDouble("end_x",-1),ey=(float)q.optDouble("end_y",-1);
                    if(!inside(s,ex,ey)){touch(s,now,now+1,MotionEvent.ACTION_CANCEL,x,y);return err("End coordinates outside viewport");}
                    s.inputUntil=SystemClock.elapsedRealtime()+210;
                    for(int i=1;i<=8;i++){final int step=i;MAIN.postDelayed(()->{if(session==s&&!s.closed){float f=step/8f;touch(s,now,SystemClock.uptimeMillis(),step==8?MotionEvent.ACTION_UP:MotionEvent.ACTION_MOVE,x+(ex-x)*f,y+(ey-y)*f);}},i*25L);}
                }
            }else if(action.equals("key")){
                Map<String,Integer> keys=new HashMap<>();
                keys.put("ArrowLeft",KeyEvent.KEYCODE_DPAD_LEFT);keys.put("ArrowRight",KeyEvent.KEYCODE_DPAD_RIGHT);keys.put("ArrowUp",KeyEvent.KEYCODE_DPAD_UP);keys.put("ArrowDown",KeyEvent.KEYCODE_DPAD_DOWN);keys.put("Enter",KeyEvent.KEYCODE_ENTER);keys.put("Space",KeyEvent.KEYCODE_SPACE);keys.put("Escape",KeyEvent.KEYCODE_ESCAPE);keys.put("Tab",KeyEvent.KEYCODE_TAB);
                String key=q.optString("key");Integer code=keys.get(key);
                if(code==null&&key.matches("[a-z]"))code=KeyEvent.KEYCODE_A+key.charAt(0)-'a';
                if(code==null)return err("Unsupported key");
                s.web.requestFocus();long now=SystemClock.uptimeMillis();s.web.dispatchKeyEvent(new KeyEvent(now,now,KeyEvent.ACTION_DOWN,code,0));final int kc=code;
                int hold=q.optInt("hold_ms",100);if(hold<20||hold>1000)hold=100;
                s.inputUntil=SystemClock.elapsedRealtime()+hold;
                MAIN.postDelayed(()->{if(session==s&&!s.closed)s.web.dispatchKeyEvent(new KeyEvent(now,SystemClock.uptimeMillis(),KeyEvent.ACTION_UP,kc,0));},hold);
            }else return err("Unsupported viewport input");
            return obj("accepted",true).put("sequence_before_input",s.frame==null?0:s.frame.seq).put("next","viewport_observe").toString();
        }catch(Exception e){return err("Viewport operation failed");}
    }
    private static boolean inside(Session s,float x,float y){return Float.isFinite(x)&&Float.isFinite(y)&&x>=0&&y>=0&&x<s.w&&y<s.h;}
    private static void touch(Session s,long down,long now,int action,float x,float y){MotionEvent event=MotionEvent.obtain(down,now,action,x,y,0);event.setSource(android.view.InputDevice.SOURCE_TOUCHSCREEN);try{s.web.dispatchTouchEvent(event);}finally{event.recycle();}}
    private static boolean safe(String p){if(p==null||p.length()>240||p.contains("\\")||p.indexOf(0)>=0)return false;for(String a:p.split("/",-1))if(a.isEmpty()||a.startsWith("."))return false;return true;}
    private static String mime(String p){String n=p.toLowerCase(Locale.ROOT);if(n.endsWith(".html"))return "text/html";if(n.endsWith(".css"))return "text/css";if(n.endsWith(".js")||n.endsWith(".mjs"))return "text/javascript";if(n.endsWith(".json"))return "application/json";if(n.endsWith(".gltf"))return "model/gltf+json";if(n.endsWith(".svg"))return "image/svg+xml";if(n.endsWith(".txt")||n.endsWith(".glsl")||n.endsWith(".vert")||n.endsWith(".frag"))return "text/plain";return null;}
    private static String assetMime(String name){
        String n=name.toLowerCase(Locale.ROOT);
        if(n.endsWith(".png"))return "image/png";if(n.endsWith(".jpg")||n.endsWith(".jpeg"))return "image/jpeg";if(n.endsWith(".webp"))return "image/webp";if(n.endsWith(".ktx2"))return "image/ktx2";
        if(n.endsWith(".glb"))return "model/gltf-binary";if(n.endsWith(".bin"))return "application/octet-stream";if(n.endsWith(".wasm"))return "application/wasm";
        if(n.endsWith(".pdf"))return "application/pdf";if(n.endsWith(".csv")||n.endsWith(".tsv")||n.endsWith(".obj")||n.endsWith(".ply")||n.endsWith(".mtl")||n.endsWith(".txt")||n.endsWith(".md"))return "text/plain";if(n.endsWith(".gltf")||n.endsWith(".json"))return "application/json";if(n.endsWith(".svg"))return "image/svg+xml";if(n.endsWith(".xml"))return "application/xml";if(n.endsWith(".html"))return "text/html";if(n.endsWith(".stl")||n.endsWith(".zip")||n.endsWith(".xlsx")||n.endsWith(".docx")||n.endsWith(".pptx")||n.endsWith(".npy")||n.endsWith(".npz")||n.endsWith(".parquet")||n.endsWith(".dat"))return "application/octet-stream";if(n.endsWith(".mp4"))return "video/mp4";if(n.endsWith(".webm"))return "video/webm";if(n.endsWith(".flac"))return "audio/flac";if(n.endsWith(".ogg"))return "audio/ogg";if(n.endsWith(".mp3"))return "audio/mpeg";if(n.endsWith(".wav"))return "audio/wav";if(n.endsWith(".woff"))return "font/woff";if(n.endsWith(".woff2"))return "font/woff2";return null;
    }
    static InputStream previewAsset(Context c,String id,int rev,String path)throws IOException{
        if(!safe(path))return null;
        if(path.equals("_qpeo/scene-state.mjs")||path.equals("_qpeo/artifact.mjs")||path.startsWith("_qpeo/three/"))
            return c.getAssets().open("viewport-libs/"+path.substring(6));
        Session s=session;
        if(s==null||s.closed||!s.id.equals(id)||s.revision!=rev)return null;
        File file=s.assets.get(path);
        return file==null?null:new FileInputStream(file);
    }
    static String previewMime(String path){String value=mime(path);return value==null?assetMime(path):value;}
    private static boolean valid(Uri u,Session s){return u!=null&&"https".equals(u.getScheme())&&HOST.equals(u.getHost())&&u.getPort()==-1&&u.getUserInfo()==null&&u.getPath()!=null&&u.getPath().startsWith("/"+s.id+"/");}
    private static WebResourceResponse deny(){return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));}
    private static void addLog(Session s,String msg){if(s.logs.size()>=12)s.logs.removeFirst();s.logs.addLast(msg.substring(0,Math.min(240,msg.length())));}
    private static void start(Context c,Session s,String entry)throws Exception{
        s.thread=new HandlerThread("qpeo-viewport-capture");s.thread.start();
        s.reader=ImageReader.newInstance(s.w,s.h,PixelFormat.RGBA_8888,3);
        s.reader.setOnImageAvailableListener(r->capture(s,r),new Handler(s.thread.getLooper()));
        DisplayManager dm=c.getSystemService(DisplayManager.class);
        s.display=dm.createVirtualDisplay("Qpeo project-only viewport",s.w,s.h,160,s.reader.getSurface(),DisplayManager.VIRTUAL_DISPLAY_FLAG_OWN_CONTENT_ONLY|DisplayManager.VIRTUAL_DISPLAY_FLAG_PRESENTATION);
        if(s.display==null)throw new IOException("No private display");
        s.presentation=new Presentation(c,s.display.getDisplay(),android.R.style.Theme_Material_NoActionBar);
        s.presentation.getWindow().addFlags(WindowManager.LayoutParams.FLAG_HARDWARE_ACCELERATED|WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE|WindowManager.LayoutParams.FLAG_FULLSCREEN);
        s.web=new WebView(s.presentation.getContext());s.web.setBackgroundColor(0xff121212);s.web.setFocusableInTouchMode(true);
        WebSettings settings=s.web.getSettings();settings.setJavaScriptEnabled(true);settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);settings.setDomStorageEnabled(false);settings.setBlockNetworkLoads(true);settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);settings.setJavaScriptCanOpenWindowsAutomatically(false);settings.setSupportMultipleWindows(false);settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.web.setWebChromeClient(new WebChromeClient(){
            @Override public boolean onConsoleMessage(ConsoleMessage m){addLog(s,m.messageLevel()+": "+m.message());return true;}
            @Override public void onPermissionRequest(PermissionRequest r){r.deny();}
            @Override public boolean onJsAlert(WebView v,String u,String m,JsResult r){r.cancel();return true;}
            @Override public boolean onJsConfirm(WebView v,String u,String m,JsResult r){r.cancel();return true;}
            @Override public boolean onJsPrompt(WebView v,String u,String m,String d,JsPromptResult r){r.cancel();return true;}
        });
        s.web.setWebViewClient(new WebViewClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
                Uri u=r.getUrl();if(s.closed||!valid(u,s)||!"GET".equals(r.getMethod()))return deny();
                String p=u.getPath().substring(s.id.length()+2);byte[] b=s.files.get(p);String mime=mime(p);InputStream stream;
                if((p.equals("_qpeo/scene-state.mjs")||p.equals("_qpeo/artifact.mjs"))||p.startsWith("_qpeo/three/")){
                    String builtin=p.substring("_qpeo/".length());
                    if(!safe(builtin))return deny();
                    mime=mime(builtin);if(mime==null)mime=assetMime(builtin);if(mime==null)return deny();
                    try{stream=c.getAssets().open("viewport-libs/"+builtin);}catch(IOException e){return deny();}
                }else
                if(b!=null&&mime!=null)stream=new ByteArrayInputStream(b);
                else{File asset=s.assets.get(p);mime=assetMime(p);if(asset==null||mime==null)return deny();try{stream=new FileInputStream(asset);}catch(IOException e){return deny();}}

                Map<String,String> headers=new HashMap<>();headers.put("Content-Security-Policy",CSP);headers.put("Cache-Control","no-store");headers.put("X-Content-Type-Options","nosniff");
                return new WebResourceResponse(mime,"UTF-8",200,"OK",headers,stream);
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return !valid(r.getUrl(),s)||!"GET".equals(r.getMethod());}
            @Override public void onPageStarted(WebView v,String u,Bitmap icon){s.navigation++;s.ready=false;s.frame=null;s.state=null;s.phase="loading";s.captureAt=0;}
            @Override public void onPageFinished(WebView v,String u){
                if(s.closed||!valid(Uri.parse(u),s)||!s.error.isEmpty())return;
                final int navigation=s.navigation;
                v.postVisualStateCallback(navigation,new WebView.VisualStateCallback(){
                    @Override public void onComplete(long id){
                        if(s.closed||navigation!=s.navigation||!s.error.isEmpty())return;
                        // WebView promises the next draw includes the DOM. The display
                        // can still have a queued background frame at this point.
                        Runnable committed=()->{
                            if(s.closed||navigation!=s.navigation||!s.error.isEmpty())return;
                            s.phase="running";s.ready=true;
                            v.invalidate();refreshState(s);
                        };
                        if(Build.VERSION.SDK_INT>=29&&v.isHardwareAccelerated()){
                            v.getViewTreeObserver().registerFrameCommitCallback(committed);
                        }else{
                            v.postOnAnimation(()->v.postOnAnimation(committed));
                        }
                        v.invalidate();
                    }
                });
            }
            @Override public void onReceivedError(WebView v,WebResourceRequest r,WebResourceError e){if(r.isForMainFrame()){s.error="Page load failed";s.phase="error";s.ready=false;}}
            @Override public void onReceivedHttpError(WebView v,WebResourceRequest r,WebResourceResponse e){if(r.isForMainFrame()){s.error="Project entry unavailable";s.phase="error";s.ready=false;}}
            @Override public boolean onRenderProcessGone(WebView v,RenderProcessGoneDetail d){s.error="Android terminated renderer";closeSession(s);return true;}
        });
        s.presentation.setOnDismissListener(d->{if(!s.closed)closeSession(s);});
        s.presentation.setContentView(s.web);s.presentation.show();
        s.presentation.getWindow().setLayout(s.w,s.h);
        s.presentation.getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_FULLSCREEN|View.SYSTEM_UI_FLAG_HIDE_NAVIGATION|View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY);
        Uri.Builder u=new Uri.Builder().scheme("https").authority(HOST).appendPath(s.id);for(String p:entry.split("/"))u.appendPath(p);s.web.loadUrl(u.build().toString());
        MAIN.postDelayed(()->tick(s),1000);
    }
    private static void tick(Session s){if(session!=s||s.closed)return;if(SystemClock.elapsedRealtime()-s.lastUse>LEASE_MS){closeSession(s);return;}if(s.ready){if(Build.VERSION.SDK_INT>=29&&s.web.getContext().getSystemService(PowerManager.class).getCurrentThermalStatus()>=PowerManager.THERMAL_STATUS_SEVERE){closeSession(s);return;}refreshState(s);}MAIN.postDelayed(()->tick(s),1000);}
    private static void refreshState(Session s){if(s.web==null||s.closed)return;s.web.evaluateJavascript(OBSERVE,raw->{if(session!=s||s.closed)return;try{Object data=new JSONTokener(raw).nextValue();if(data instanceof String&&((String)data).length()<18000){s.state=new JSONObject((String)data);s.stateAt=SystemClock.elapsedRealtime();}}catch(Exception ignored){}});}
    private static void capture(Session s,ImageReader r){
        int navigation=s.navigation;
        try(Image im=r.acquireLatestImage()){
            if(im==null||s.closed||!s.ready)return;
            long now=SystemClock.elapsedRealtime();if(now-s.captureAt<450)return;s.captureAt=now;
            Image.Plane plane=im.getPlanes()[0];if(plane.getPixelStride()!=4)return;
            Bitmap b=Bitmap.createBitmap(s.w,s.h,Bitmap.Config.ARGB_8888);Bitmap crop=b;
            try{java.nio.ByteBuffer src=plane.getBuffer(),packed=java.nio.ByteBuffer.allocateDirect(s.w*s.h*4);
                for(int y=0;y<s.h;y++){java.nio.ByteBuffer row=src.duplicate();row.position(y*plane.getRowStride());row.limit(y*plane.getRowStride()+s.w*4);packed.put(row);}
                packed.rewind();b.copyPixelsFromBuffer(packed);
                for(int quality=78;quality>=18;quality-=12){ByteArrayOutputStream out=new ByteArrayOutputStream();crop.compress(Bitmap.CompressFormat.JPEG,quality,out);if(out.size()<=42000){if(session==s&&!s.closed&&s.ready&&navigation==s.navigation)s.frame=new Frame(++s.seq,now,Base64.encodeToString(out.toByteArray(),Base64.NO_WRAP));break;}}
            }finally{if(crop!=null&&crop!=b)crop.recycle();b.recycle();}
        }catch(Exception ignored){}
    }
    private static JSONObject status(Session s,boolean include)throws JSONException{
        Frame f=s.frame;JSONObject o=new JSONObject().put("phase",s.phase).put("engine","webview").put("revision",s.revision).put("width",s.w).put("height",s.h).put("sequence",f==null?0:f.seq).put("frame_age_ms",f==null?JSONObject.NULL:SystemClock.elapsedRealtime()-f.at).put("state_age_ms",s.state==null?JSONObject.NULL:SystemClock.elapsedRealtime()-s.stateAt).put("error_detail",s.error);
        if(include){o.put("state",s.state==null?JSONObject.NULL:s.state);o.put("asset_count",s.assets.size());o.put("console",new JSONArray(s.logs));if(f!=null)o.put("frame",f.data);}
        return o;
    }
    private static void closeSession(Session s){
        if(s==null||s.closed)return;s.closed=true;s.ready=false;s.frame=null;s.exportPending=false;RuntimeArtifactIO.remove(s.exportDir);s.exportDir=null;if(session==s)session=null;
        if(s.presentation!=null)try{s.presentation.dismiss();}catch(Exception ignored){}
        if(s.web!=null){try{s.web.stopLoading();s.web.destroy();}catch(Exception ignored){}s.web=null;}
        if(s.display!=null)s.display.release();
        if(s.reader!=null)s.reader.close();
        if(s.thread!=null)s.thread.quitSafely();
    }
}
