package id.qpeo.verify;

import android.app.*;
import android.content.*;
import android.graphics.*;
import android.os.*;
import android.util.Base64;
import android.webkit.WebView;
import id.qpeo.local.LiveViewport;
import org.json.*;
import java.nio.charset.StandardCharsets;


// Emulator-only Android test hosted by a stock scripting app. The only input is this fixture.
public final class WebProbe {
    static final String ID="0123456789abcdef0123456789abcdef";
    static Context context;
    static JSONObject call(String op, JSONObject args) throws Exception {
        args.put("workspace",ID).put("op",op).put("revision",1);
        JSONObject result=new JSONObject(LiveViewport.request(context,args.toString()));
        if(result.has("error"))throw new AssertionError(result.getString("error"));
        return result;
    }
    static long observe(boolean tapped,long prev)throws Exception {
        JSONObject last=null;
        long deadline=SystemClock.elapsedRealtime()+30000;
        while(SystemClock.elapsedRealtime()<deadline){
            last=call("observe",new JSONObject());
            JSONObject state=last.optJSONObject("state");
            JSONObject scene=state==null?null:state.optJSONObject("project_state");
            if(scene!=null && last.has("frame") && last.getLong("sequence")>prev && scene.getBoolean("clicked")==tapped) {
                byte[] jpeg=Base64.decode(last.getString("frame"),Base64.DEFAULT);
                Bitmap bitmap=BitmapFactory.decodeByteArray(jpeg,0,jpeg.length);
                int pixel=bitmap.getPixel(300,300);
                bitmap.recycle();
                if((tapped?1:-1)*(Color.green(pixel)-Color.red(pixel))>80){
                    android.util.Log.i("QpeoCheck","WEB_FRAME sequence="+last.getLong("sequence")+" rgb="+Integer.toHexString(pixel)+" state="+scene);
                    return last.getLong("sequence");
                }
            }
            SystemClock.sleep(250);
        }
        if(last!=null)last.remove("frame");
        throw new AssertionError("Frame timeout "+last);
    }
    static void test()throws Exception {
        String html="<meta name='viewport' content='width=device-width,initial-scale=1'><style>body{margin:0;background:#c02020}button{width:160px;height:100px}</style><button>Go</button><script>window.qpeoVisualState={clicked:false};document.querySelector('button').onclick=()=>{document.body.style.background='#20c020';qpeoVisualState.clicked=true}</script>";
        JSONObject file=new JSONObject().put("path","index.html").put("data",Base64.encodeToString(html.getBytes(StandardCharsets.UTF_8),Base64.NO_WRAP));
        call("open",new JSONObject().put("entry","index.html").put("width",480).put("height",480).put("files",new JSONArray().put(file)));
        long before=observe(false,0);
        call("input",new JSONObject().put("action","tap").put("x",60).put("y",45));
        observe(true,before);
        call("close",new JSONObject());
        if(!"closed".equals(call("status",new JSONObject()).getString("phase")))throw new AssertionError("Not closed");
        android.util.Log.i("QpeoCheck","ANDROID_WEBVIEW_PASS");
    }
    public static void run(Context host) {
        if(!Build.PRODUCT.startsWith("sdk")||Looper.myLooper()==Looper.getMainLooper())
            throw new IllegalStateException("Emulator worker only");
        context=host.getApplicationContext();
        android.util.Log.i("QpeoCheck","WEB_PROVIDER "+WebView.getCurrentWebViewPackage());
        try {
            // The disposable emulator forwards only to the local test fixture.
            try(java.net.Socket channel=new java.net.Socket("127.0.0.1",37996)){
                channel.setSoTimeout(20000);
                java.io.BufferedReader in=new java.io.BufferedReader(new java.io.InputStreamReader(channel.getInputStream(), StandardCharsets.UTF_8));
                java.io.PrintWriter out=new java.io.PrintWriter(channel.getOutputStream(),true);
                String request;
                while((request=in.readLine())!=null){
                    if(request.equals("done"))break;
                    out.println(LiveViewport.request(context,request));
                }
            }
            id.qpeo.local.OverlayProbe.check(context);
            test();
        } catch(Throwable e) {
            android.util.Log.e("QpeoCheck","WEB_FAIL",e);
        }
    }
}
