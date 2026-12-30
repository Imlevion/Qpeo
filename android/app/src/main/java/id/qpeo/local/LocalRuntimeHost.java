package id.qpeo.local;

import android.app.ActivityManager;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.os.Handler;
import android.os.Looper;
import android.os.PowerManager;
import android.util.Base64;
import android.webkit.*;
import org.json.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.concurrent.TimeUnit;
import okhttp3.*;

/** Off-screen, isolated web renderer. No native JavaScript bridge, filesystem or arbitrary network. */
public final class LocalRuntimeHost {
    private static final String ROOT="https://qpeo-local-runtime.invalid/";
    private static final String ASSETS="localruntime/";
    private static final String CSP="default-src 'none'; script-src 'self' 'unsafe-eval' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; img-src 'self' data: blob:; style-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'";
    private static final Handler MAIN=new Handler(Looper.getMainLooper());
    private static final OkHttpClient HTTP=new OkHttpClient.Builder().followRedirects(false).followSslRedirects(false)
      .connectTimeout(15,TimeUnit.SECONDS).callTimeout(80,TimeUnit.SECONDS).build();
    private static final long MAX_CACHE=256L*1024*1024, MAX_PACKAGE=48L*1024*1024;
    private static WebView view;
    private static String workspace="", job="";
    private static JSONObject result;
    private static boolean pending=false;
    private static long generation=0;
    private static Map<String,String> packages;
    private static String error(String message) { return new JSONObject(Collections.singletonMap("error",message)).toString(); }
    public static synchronized String request(Context c,String body) {
        try {
            if(body.length()>6*1024*1024)return error("Local request exceeds budget");
            JSONObject q=new JSONObject(body);
            String w=q.getString("workspace"), op=q.getString("op"), j=q.optString("job");
            if(!w.matches("[0-9a-f]{32}")||(!j.isEmpty()&&!j.matches("[0-9a-f]{16}")))return error("Invalid local session");
            if(op.equals("start")) {
                if(pending)return error("Local runtime busy");
                ActivityManager.MemoryInfo mem=new ActivityManager.MemoryInfo();
                ((ActivityManager)c.getSystemService(Context.ACTIVITY_SERVICE)).getMemoryInfo(mem);
                if(mem.lowMemory||mem.availMem<256L*1024*1024)return error("Not enough available phone memory");
                if(android.os.Build.VERSION.SDK_INT>=29&&((PowerManager)c.getSystemService(Context.POWER_SERVICE)).getCurrentThermalStatus()>=PowerManager.THERMAL_STATUS_SEVERE)return error("Phone is too hot; retry when cool");
                int secs=q.getInt("seconds");if(secs<10||secs>300||j.isEmpty())return error("Invalid runtime limit");
                workspace=w;job=j;result=null;pending=true;long g=++generation;
                Context ctx=c.getApplicationContext();
                MAIN.post(()->launch(ctx,q,g));
                MAIN.postDelayed(()->finish(g,object("error","Local execution timed out")),secs*1000L);
                return "{\"pending\":true}";
            }
            if(!w.equals(workspace))return error("Unknown local workspace");
            if(op.equals("close")||(op.equals("cancel")&&j.equals(job))) {
                pending=false;result=object("error","Local execution cancelled");++generation;
                MAIN.post(LocalRuntimeHost::destroy);return result.toString();
            }
            if(op.equals("poll")&&j.equals(job))return pending?"{\"pending\":true}":result==null?error("No result"):result.toString();
            return error("Unknown local job");
        } catch(Exception ex) { return error("Local runtime request failed"); }
    }
    private static JSONObject object(String key,String value){return new JSONObject(Collections.singletonMap(key,value));}
    private static synchronized boolean active(long g){return pending&&generation==g;}
    private static void destroy(){if(view!=null){WebView old=view;view=null;old.stopLoading();old.destroy();}}
    private static synchronized void finish(long g,JSONObject res) {
        if(!active(g))return;pending=false;result=res;destroy();
    }
    private static void launch(Context c,JSONObject q,long g) {
        if(!active(g))return;
        try {
            destroy();view=new WebView(c);
            WebSettings s=view.getSettings();s.setJavaScriptEnabled(true);s.setAllowFileAccess(false);s.setAllowContentAccess(false);
            s.setDomStorageEnabled(false);s.setJavaScriptCanOpenWindowsAutomatically(false);
            s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
            view.setWebViewClient(new WebViewClient(){
                boolean started=false;
                @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return true;}
                @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
                    if(!"GET".equals(r.getMethod()))return denied();
                    return resource(c,r.getUrl().toString());
                }
                @Override public void onPageFinished(WebView v,String url){
                    if(!active(g)||started||!url.equals(ROOT+"index.html"))return;
                    started=true;
                    v.evaluateJavascript("window.qpeoStart("+q.toString().replace("\u2028","\\u2028").replace("\u2029","\\u2029")+")",x->{
                        if(!"true".equals(x)){finish(g,object("error","Local worker failed to start"));return;}
                        MAIN.postDelayed(()->poll(g),300);
                    });
                }
                @Override public boolean onRenderProcessGone(WebView v,RenderProcessGoneDetail d){
                    finish(g,object("error","Android stopped the local renderer; reduce memory use"));return true;
                }
            });
            view.loadUrl(ROOT+"index.html");
        }catch(Exception e){finish(g,object("error","Unable to initialize Android WebView runtime"));}
    }
    private static void poll(long g){
        if(!active(g)||view==null)return;
        view.evaluateJavascript("window.qpeoPoll()",raw->{
            if(!active(g))return;
            try{
                Object value=new JSONTokener(raw).nextValue();
                if(value instanceof String&&!value.equals("null")){
                    JSONObject r=new JSONObject((String)value);
                    if(!job.equals(r.optString("job")))throw new IOException("Wrong job");
                    String frame=r.optString("frame","");
                    r.remove("frame");r.remove("job");
                    if(!frame.isEmpty()&&!frame.equals("null")){
                        String image=jpeg(frame);
                        if(image!=null)r.put("frame",image);
                        else r.put("output",r.optString("output")+"\nPreview rejected: invalid image or exceeds budget.");
                    }
                    finish(g,r);return;
                }
            }catch(Exception e){finish(g,object("error","Invalid local worker response"));return;}
            MAIN.postDelayed(()->poll(g),300);
        });
    }
    private static String jpeg(String encoded)throws Exception{
        if(encoded.length()>2800000)return null;
        byte[] b=Base64.decode(encoded,Base64.DEFAULT);
        BitmapFactory.Options bounds=new BitmapFactory.Options();bounds.inJustDecodeBounds=true;BitmapFactory.decodeByteArray(b,0,b.length,bounds);
        if(bounds.outWidth<1||bounds.outHeight<1||bounds.outWidth>4096||bounds.outHeight>4096)return null;
        BitmapFactory.Options opt=new BitmapFactory.Options();opt.inSampleSize=1;
        while(Math.max(bounds.outWidth,bounds.outHeight)/opt.inSampleSize>1200)opt.inSampleSize*=2;
        Bitmap bitmap=BitmapFactory.decodeByteArray(b,0,b.length,opt);if(bitmap==null)return null;
        try{
            for(int size=900;size>=240;size-=165){
                float scale=Math.min(1f,(float)size/Math.max(bitmap.getWidth(),bitmap.getHeight()));
                Bitmap small=Bitmap.createScaledBitmap(bitmap,Math.max(1,Math.round(bitmap.getWidth()*scale)),Math.max(1,Math.round(bitmap.getHeight()*scale)),true);
                try{for(int quality=80;quality>=35;quality-=15){ByteArrayOutputStream out=new ByteArrayOutputStream();small.compress(Bitmap.CompressFormat.JPEG,quality,out);if(out.size()<=42000)return Base64.encodeToString(out.toByteArray(),Base64.NO_WRAP);}}
                finally{if(small!=bitmap)small.recycle();}
            }
        }finally{bitmap.recycle();}
        return null;
    }
    private static WebResourceResponse denied(){return new WebResourceResponse("text/plain","UTF-8",403,"Forbidden",Collections.emptyMap(),new ByteArrayInputStream(new byte[0]));}
    private static WebResourceResponse resource(Context c,String url){
        if(!url.startsWith(ROOT))return denied();
        String path=url.substring(ROOT.length());
        if(!path.matches("(?:index\\.html|host\\.js|worker\\.js|pyodide/[A-Za-z0-9_.+-]+)")||path.contains(".."))return denied();
        try{
            InputStream stream;
            try{stream=c.getAssets().open(ASSETS+path);}
            catch(IOException absent){if(!path.startsWith("pyodide/"))return denied();stream=packageFile(c,path.substring(8));}
            String mime=path.endsWith(".html")?"text/html":path.endsWith(".js")||path.endsWith(".mjs")?"text/javascript":path.endsWith(".wasm")?"application/wasm":path.endsWith(".json")?"application/json":"application/octet-stream";
            Map<String,String> headers=new HashMap<>();headers.put("Content-Security-Policy",CSP);headers.put("Cache-Control","no-store");headers.put("X-Content-Type-Options","nosniff");
            return new WebResourceResponse(mime,"UTF-8",200,"OK",headers,stream);
        }catch(Exception e){return denied();}
    }
    private static final Object PACKAGE_LOCK=new Object();
    private static InputStream packageFile(Context c,String filename)throws Exception{ synchronized(PACKAGE_LOCK){
        if(packages==null){
            try(InputStream in=c.getAssets().open(ASSETS+"pyodide/pyodide-lock.json")){
                ByteArrayOutputStream out=new ByteArrayOutputStream();byte[] b=new byte[8192];int n;while((n=in.read(b))!=-1)out.write(b,0,n);
                JSONObject lock=new JSONObject(out.toString("UTF-8")).getJSONObject("packages");
                Map<String,String> list=new HashMap<>();
                for(Iterator<String> it=lock.keys();it.hasNext();){JSONObject p=lock.getJSONObject(it.next());String name=p.optString("file_name"),hash=p.optString("sha256");if(name.matches("[A-Za-z0-9_.+-]+")&&hash.matches("[a-f0-9]{64}"))list.put(name,hash);}
                packages=list;
            }
        }
        String expected=packages.get(filename);if(expected==null)throw new IOException("Package not in lock");
        File cache=new File(c.getCacheDir(),"qpeo-pyodide-0.27.7");if(!cache.isDirectory()&&!cache.mkdirs())throw new IOException("Cannot create package cache");
        File file=new File(cache,filename);
        if(file.isFile()&&hash(file).equals(expected)){file.setLastModified(System.currentTimeMillis());return new FileInputStream(file);}
        file.delete();
        File[] existing=cache.listFiles();long total=0;if(existing!=null){Arrays.sort(existing,Comparator.comparingLong(File::lastModified));for(File f:existing)total+=f.length();for(File f:existing){if(total+MAX_PACKAGE<=MAX_CACHE)break;long len=f.length();if(f.delete())total-=len;}}
        File temp=File.createTempFile("pkg-",".tmp",cache);
        try(Response response=HTTP.newCall(new Request.Builder().url("https://cdn.jsdelivr.net/pyodide/v0.27.7/full/"+filename).build()).execute()){
            if(!response.isSuccessful()||response.body()==null)throw new IOException("Package unavailable");
            try(InputStream in=response.body().byteStream();OutputStream out=new FileOutputStream(temp)){byte[] b=new byte[16384];int n;long count=0;while((n=in.read(b))!=-1){count+=n;if(count>MAX_PACKAGE)throw new IOException("Package too large");out.write(b,0,n);}}
            if(!hash(temp).equals(expected)||!temp.renameTo(file))throw new IOException("Package integrity failure");
            return new FileInputStream(file);
        }finally{temp.delete();}
    }}
    private static String hash(File f)throws Exception{
        MessageDigest md=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[16384];int n;while((n=in.read(b))!=-1)md.update(b,0,n);}
        StringBuilder h=new StringBuilder();for(byte b:md.digest())h.append(String.format(Locale.ROOT,"%02x",b&255));return h.toString();
    }
}
