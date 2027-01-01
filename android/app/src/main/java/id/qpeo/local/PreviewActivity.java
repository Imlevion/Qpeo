package id.qpeo.local;

import android.app.Activity;
import android.app.AlertDialog;
import android.app.PictureInPictureParams;
import android.content.res.Configuration;
import android.util.Rational;
import android.content.Intent;
import android.graphics.*;
import android.net.Uri;
import android.os.*;
import android.view.*;
import android.webkit.*;
import android.widget.*;
import com.chaquo.python.Python;
import org.json.JSONObject;
import java.io.*;
import java.util.*;
import java.util.concurrent.*;

/** Real local rendering, with explicit user consent before a frame is sent to MCP. */
public final class PreviewActivity extends Activity {
    private static final String HOST="qpeo-preview.invalid";
    private static final int PICK_RENDER=41, INK=StudioStyle.INK, PAPER=StudioStyle.CREAM;
    private static final String CSP="default-src 'none'; script-src 'self' 'unsafe-inline' 'unsafe-eval'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; font-src 'self' data:; media-src 'self' blob: data:; connect-src 'self'; worker-src 'none'; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'";
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private TextView status,frameNotice;
    private final PreviewLifecycle lifecycle=new PreviewLifecycle();
    private Button share,refresh,importImage,runtimeFrame;
    private CheckBox autoShare,audio;
    private final ExecutorService soundWorker=Executors.newSingleThreadExecutor();
    private volatile int soundGeneration;
    private void playNative(int generation,String id){
        android.media.AudioTrack track=null;
        try{
            int channel=android.media.AudioFormat.CHANNEL_OUT_MONO;
            int encoding=android.media.AudioFormat.ENCODING_PCM_16BIT;
            int min=android.media.AudioTrack.getMinBufferSize(24000,channel,encoding);
            if(min<=0)throw new IllegalStateException();
            track=new android.media.AudioTrack(android.media.AudioManager.STREAM_MUSIC,24000,channel,encoding,
                Math.max(min,9600),android.media.AudioTrack.MODE_STREAM);
            track.play();
            boolean initial=true;
            while(soundGeneration==generation){
                String pcm=python("visual_audio",id).toString();
                if(!initial&&!pcm.isEmpty()&&soundGeneration==generation){
                    byte[] bytes=android.util.Base64.decode(pcm,android.util.Base64.DEFAULT);
                    if(track.write(bytes,0,bytes.length)<0)throw new IllegalStateException();
                }
                initial=false;
                Thread.sleep(36);
            }
        }catch(Exception ex){
            ui.post(()->{if(generation==soundGeneration){audio.setChecked(false);status.setText("Native audio unavailable. Restart the viewport.");}});
        }finally{if(track!=null)track.release();}
    }
    private long nextAutoCapture=0;
    private WebView web;
    private FrameLayout stage;
    private LinearLayout top,bottom;
    private ScrollView topScroll,bottomScroll;
    private Button floating;
    private ImageView image;
    private Bitmap imported;
    private volatile String workspace=null,provider="";
    private volatile String runtimeId="";
    private String entry=null;
    private boolean resumeOverlay=false;
    private int canvasWidth=0,canvasHeight=0;
    private int revision=-1,rendered=-1,importedRevision=-1;
    private boolean freshLive=false;
    private boolean connected=false,stopped=true,loading=true,busy=false,importMode=false,runtimeMode=false,liveMode=false,polling=false;
    private Object python(String name,Object...args) {
        return Python.getInstance().getModule("qpeo_android").callAttr(name,args);
    }
    private int dp(int n){return Math.round(n*getResources().getDisplayMetrics().density);}
    private Button button(String text,Runnable action){
        Button b=new Button(this);
        b.setText(text);b.setTextColor(INK);b.setAllCaps(false);b.setTextSize(14);b.setMinHeight(dp(48));b.setSingleLine(false);
        StudioStyle.action(b,StudioStyle.CREAM);b.setOnClickListener(v->action.run());return b;
    }

    private LinearLayout.LayoutParams spaced(int width,int height,float weight,int left,int top,int right,int bottom){
        LinearLayout.LayoutParams p=new LinearLayout.LayoutParams(width,height,weight);
        p.setMargins(dp(left),dp(top),dp(right),dp(bottom));return p;
    }

    @Override public void onCreate(Bundle saved){
        super.onCreate(saved);
        getWindow().setStatusBarColor(PAPER);getWindow().setNavigationBarColor(PAPER);
        getWindow().getDecorView().setSystemUiVisibility(View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR|View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR);
        LinearLayout root=new LinearLayout(this);root.setOrientation(LinearLayout.VERTICAL);root.setBackgroundColor(PAPER);
        root.setOnApplyWindowInsetsListener((v,ins)->{
            if(Build.VERSION.SDK_INT>=35){
                android.graphics.Insets bars=ins.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());
                v.setPadding(bars.left,bars.top,bars.right,bars.bottom);
            }
            return ins;
        });
        LinearLayout topControls=new LinearLayout(this);topControls.setOrientation(LinearLayout.VERTICAL);
        LinearLayout bottomControls=new LinearLayout(this);bottomControls.setOrientation(LinearLayout.VERTICAL);
        topScroll=new ControlScroll(this);bottomScroll=new ControlScroll(this);
        topScroll.addView(topControls);bottomScroll.addView(bottomControls);
        root.addView(topScroll,new LinearLayout.LayoutParams(-1,-2));
        top=new LinearLayout(this);top.setGravity(Gravity.CENTER_VERTICAL);top.setPadding(dp(8),dp(4),dp(8),0);
        Button back=button("‹",this::finish);back.setTextSize(23);back.setContentDescription("Back to Qpeo");StudioStyle.action(back,StudioStyle.GOLD);back.setTextSize(22);back.setMinimumWidth(dp(48));top.addView(back,spaced(-2,-2,0,0,0,8,0));
        TextView title=new TextView(this);title.setText("Preview");title.setTextColor(INK);title.setTextSize(21);title.setTypeface(null,android.graphics.Typeface.BOLD);
        top.addView(title,new LinearLayout.LayoutParams(0,-2,1));
        Button rotate=button("⟳",()->setRequestedOrientation(
            getResources().getConfiguration().orientation==Configuration.ORIENTATION_LANDSCAPE
            ?android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_PORTRAIT
            :android.content.pm.ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE));
        rotate.setContentDescription("Rotate preview");rotate.setMinimumWidth(dp(44));top.addView(rotate,spaced(dp(48),-2,0,0,0,0,0));
        refresh=button("Web ↻",()->{importMode=false;runtimeMode=false;liveMode=false;freshLive=false;releaseImport();loadEntry();});top.addView(refresh,spaced(-2,-2,0,8,0,0,0));
        topControls.addView(top);
        LinearLayout modes=new LinearLayout(this);
        runtimeFrame=button("Live viewport",this::showRuntimeFrame);
        StudioStyle.action(runtimeFrame,StudioStyle.INK);
        modes.addView(runtimeFrame,spaced(0,-2,1,0,0,6,0));
        floating=button("Float ↗",this::floatViewport);StudioStyle.action(floating,StudioStyle.MINT);
        floating.setVisibility(View.VISIBLE);
        modes.addView(floating,spaced(0,-2,1,6,0,0,0));
        topControls.addView(modes,spaced(-1,-2,0,12,10,12,0));
        status=new TextView(this);status.setTextColor(INK);status.setTextSize(13);status.setPadding(dp(16),dp(5),dp(16),dp(10));status.setText("Opening the selected workspace…");topControls.addView(status);
        stage=new FrameLayout(this);stage.setBackground(StudioStyle.paper(stage,0xff102738,0,18));stage.setClipToOutline(true);
        web=new WebView(this);web.setBackgroundColor(0xffffffff);
        WebSettings settings=web.getSettings();
        settings.setJavaScriptEnabled(true);settings.setAllowFileAccess(false);settings.setAllowContentAccess(false);
        settings.setAllowFileAccessFromFileURLs(false);settings.setAllowUniversalAccessFromFileURLs(false);
        settings.setBlockNetworkLoads(true);settings.setDomStorageEnabled(false);
        settings.setUseWideViewPort(true);settings.setLoadWithOverviewMode(true);
        web.setFocusableInTouchMode(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        settings.setSupportMultipleWindows(false);settings.setJavaScriptCanOpenWindowsAutomatically(false);
        web.setWebChromeClient(new WebChromeClient(){
            @Override public void onPermissionRequest(PermissionRequest r){r.deny();}
            @Override public boolean onJsAlert(WebView v,String u,String m,JsResult r){r.cancel();return true;}
            @Override public boolean onJsConfirm(WebView v,String u,String m,JsResult r){r.cancel();return true;}
            @Override public boolean onJsPrompt(WebView v,String u,String m,String d,JsPromptResult r){r.cancel();return true;}
        });
        web.setWebViewClient(new WebViewClient(){
            @Override public WebResourceResponse shouldInterceptRequest(WebView v,WebResourceRequest r){
                Uri u=r.getUrl();String id=workspace;
                if(id==null||!"GET".equals(r.getMethod())||!valid(u,id))return blocked();
                try{
                    String path=u.getPath().substring(id.length()+2);


                    Map<String,String> headers=new HashMap<>();headers.put("Content-Security-Policy",CSP);
                    headers.put("Cache-Control","no-store");headers.put("X-Content-Type-Options","nosniff");
                    String mime=LiveViewport.previewMime(path);
                    InputStream asset=mime==null?null:LiveViewport.previewAsset(PreviewActivity.this,runtimeId,revision,path);
                    if(asset!=null)return new WebResourceResponse(mime,null,200,"OK",headers,asset);
                    JSONObject data=new JSONObject(python("visual_file",id,path).toString());
                    byte[] raw=android.util.Base64.decode(data.getString("data"),android.util.Base64.DEFAULT);
                    return new WebResourceResponse(data.getString("mime"),"UTF-8",200,"OK",headers,new ByteArrayInputStream(raw));
                }catch(Exception ex){return blocked();}
            }
            @Override public boolean shouldOverrideUrlLoading(WebView v,WebResourceRequest r){return !valid(r.getUrl(),workspace)||!"GET".equals(r.getMethod());}
            @Override public boolean shouldOverrideUrlLoading(WebView v,String url){return !valid(Uri.parse(url),workspace);}
            @Override public void onPageFinished(WebView v,String url){
                if(!importMode&&valid(Uri.parse(url),workspace)&&String.valueOf(revision).equals(Uri.parse(url).getQueryParameter("rev"))&&rendered==revision&&!loadFailed){loading=false;fitCanvas();updateStatus();}
            }
            @Override public void onReceivedError(WebView v,WebResourceRequest r,WebResourceError e){
                if(r.isForMainFrame()&&!importMode){loadFailed=true;loading=true;status.setText("Preview could not load. Try Refresh or import a real render.");updateButtons();}
            }
            @Override public void onReceivedHttpError(WebView v,WebResourceRequest r,WebResourceResponse e){
                if(r.isForMainFrame()&&!importMode){loadFailed=true;loading=true;status.setText("Preview resource is unavailable.");updateButtons();}
            }
        });
        stage.addView(web,new FrameLayout.LayoutParams(-1,-1));
        image=new ImageView(this);image.setScaleType(ImageView.ScaleType.FIT_CENTER);image.setVisibility(View.GONE);stage.addView(image,new FrameLayout.LayoutParams(-1,-1));
        frameNotice=new TextView(this);frameNotice.setTextColor(0xfff8f8f8);frameNotice.setTextSize(12);
        frameNotice.setBackgroundColor(0xd9202020);frameNotice.setPadding(dp(8),dp(5),dp(8),dp(5));
        frameNotice.setVisibility(View.GONE);stage.addView(frameNotice,new FrameLayout.LayoutParams(-1,-2,Gravity.BOTTOM));
        root.addView(stage,spaced(-1,0,1,10,0,10,4));
        bottom=new LinearLayout(this);bottom.setPadding(dp(8),dp(6),dp(8),dp(6));
        importImage=button("Import render",()->{
            Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*");
            try{importedRevision=revision;startActivityForResult(i,PICK_RENDER);}catch(Exception ex){status.setText("No image picker available.");}
        });
        share=button("Share with AI",this::capture);StudioStyle.action(share,StudioStyle.GOLD);StudioStyle.action(importImage,StudioStyle.MINT);
        bottom.addView(importImage,spaced(0,-2,1,0,0,6,0));
        bottom.addView(share,spaced(0,-2,1.4f,6,0,0,0));bottomControls.addView(bottom);root.addView(bottomScroll,new LinearLayout.LayoutParams(-1,-2));
        autoShare=new CheckBox(this);
        autoShare.setButtonTintList(android.content.res.ColorStateList.valueOf(0xff126963));autoShare.setText("Auto-share while Preview is open");autoShare.setTextColor(INK);
        autoShare.setPadding(dp(8),0,dp(8),dp(6));bottomControls.addView(autoShare,spaced(-1,-2,0,0,6,0,0));
        audio=new CheckBox(this);audio.setText("Linux audio · QPEO_AUDIO_FIFO");audio.setVisibility(View.GONE);
        bottomControls.addView(audio);
        audio.setOnCheckedChangeListener((v,on)->{
            int generation=++soundGeneration;
            String id=workspace;
            if(on&&id!=null)soundWorker.execute(()->playNative(generation,id));
        });
        autoShare.setOnClickListener(v->{
            if(!autoShare.isChecked())return;
            autoShare.setChecked(false);
            final String id=workspace,target=provider;
            new AlertDialog.Builder(this).setTitle("Enable visual feedback?")
                .setMessage("Only this project's rendered WebView frames will be made available to "+target+
                    " while Preview is open. No device screen, other apps or imported images. The last shared frame remains available until replaced or the project closes. You can stop future captures anytime.")
                .setNegativeButton("Cancel",null).setPositiveButton("Enable",(d,w)->{
                    if(!stopped&&Objects.equals(id,workspace)&&Objects.equals(target,provider)&&!importMode){
                        autoShare.setChecked(true);nextAutoCapture=0;
                    }
                }).show();
        });
        setContentView(root);root.requestApplyInsets();updateButtons();
    }
    private static final class ControlScroll extends ScrollView {
        ControlScroll(android.content.Context c){super(c);setFillViewport(false);}
        @Override protected void onMeasure(int w,int h){
            int available=MeasureSpec.getSize(h);
            int max=Math.max(1,Math.round(getResources().getConfiguration().screenHeightDp*getResources().getDisplayMetrics().density*.24f));
            super.onMeasure(w,MeasureSpec.makeMeasureSpec(Math.min(available,max),MeasureSpec.AT_MOST));
        }
    }
    private boolean loadFailed=false;
    private static boolean valid(Uri u,String id){
        return id!=null&&"https".equals(u.getScheme())&&HOST.equals(u.getHost())&&u.getPort()==-1&&u.getUserInfo()==null&&u.getPath()!=null&&u.getPath().startsWith("/"+id+"/");
    }
    private static WebResourceResponse blocked(){
        Map<String,String> h=new HashMap<>();h.put("Content-Security-Policy","default-src 'none'");h.put("Cache-Control","no-store");
        return new WebResourceResponse("text/plain","UTF-8",403,"Blocked",h,new ByteArrayInputStream(new byte[0]));
    }
    private void updateButtons(){
        share.setEnabled(connected&&workspace!=null&&!busy&&!loading&&!runtimeMode&&(importMode?imported!=null&&importedRevision==revision:entry!=null&&rendered==revision));
        if(runtimeFrame!=null)runtimeFrame.setEnabled(workspace!=null&&!busy);
        if(floating!=null)floating.setEnabled(workspace!=null&&!busy&&(runtimeMode?(!liveMode||freshLive):(!importMode&&!loading&&entry!=null)));
        refresh.setEnabled(workspace!=null&&!busy);importImage.setEnabled(workspace!=null&&!busy);
        if(autoShare!=null)autoShare.setVisibility(runtimeMode||importMode?View.GONE:View.VISIBLE);
        if(autoShare!=null)autoShare.setEnabled(connected&&workspace!=null&&!importMode&&entry!=null);
    }
    private void updateStatus(){
        if(runtimeMode){updateButtons();return;}
        if(importMode)status.setText(importedRevision==revision?"Imported render · not verified against the source · sharing to "+provider:"Project changed. Import a new render before sharing.");
        else if(entry==null)status.setText("No HTML entry. Import a rendered image from your renderer.");
        else if(!loadFailed)status.setText((loading?"Rendering…":"Live local preview")+" · revision "+revision+" · "+provider+"\n"+entry);
        updateButtons();
    }
    private void fitCanvas(){
        // Fit only a single game canvas. Leave document layouts and drawing buffers intact.
        web.evaluateJavascript("(()=>{const cs=document.querySelectorAll('canvas');if(cs.length!==1)return null;"+
            "const c=cs[0];if(!c.width||!c.height)return null;"+
            "if(!window.__qpeoFit){const fit=()=>{let r=c.getBoundingClientRect();"+
            "if(r.width>innerWidth+1||r.height>innerHeight+1||c.dataset.qpeoFit){"+
            "const k=Math.min(innerWidth/c.width,innerHeight/c.height);c.dataset.qpeoFit='1';"+
            "c.style.setProperty('width',c.width*k+'px','important');c.style.setProperty('height',c.height*k+'px','important');"+
            "c.style.display='block';c.style.margin='auto'}};window.__qpeoFit=fit;addEventListener('resize',fit)}"+
            "window.__qpeoFit();return [c.width,c.height]})()",raw->{
                try{org.json.JSONArray dims=new org.json.JSONArray(raw);canvasWidth=dims.getInt(0);canvasHeight=dims.getInt(1);}
                catch(Exception ignored){}
            });
    }
    private void loadEntry(){
        canvasWidth=canvasHeight=0;
        frameNotice.setVisibility(View.GONE);loading=true;loadFailed=false;rendered=revision;image.setVisibility(View.GONE);web.setVisibility(View.VISIBLE);
        if(entry==null){web.setVisibility(View.INVISIBLE);updateStatus();return;}
        Uri.Builder u=new Uri.Builder().scheme("https").authority(HOST).appendPath(workspace);
        for(String part:entry.split("/"))u.appendPath(part);
        web.loadUrl(u.appendQueryParameter("rev",String.valueOf(revision)).build().toString());updateStatus();
    }
    private final Runnable poll=new Runnable(){public void run(){
        if(!lifecycle.visible()||polling)return;polling=true;
        final long generation=lifecycle.token();
        final String expected=workspace;
        io.execute(()->{
            try{
                JSONObject d=new JSONObject((expected==null?python("visual_state"):python("visual_state",expected)).toString());
                ui.post(()->{
                    polling=false;if(!lifecycle.accepts(generation)){if(lifecycle.visible())ui.post(this);return;}
                    String id=d.optString("id");int next=d.optInt("revision");String nextEntry=d.isNull("entry")?null:d.optString("entry");
                    String nextProvider=d.optString("provider");
                    connected=d.optBoolean("connected",true);
                    if(!connected)autoShare.setChecked(false);
                    boolean first=workspace==null;boolean changed=workspace==null||next!=revision||!Objects.equals(entry,nextEntry);
                    if(!Objects.equals(workspace,id)||!Objects.equals(provider,nextProvider))autoShare.setChecked(false);
                    boolean soundAvailable=d.optBoolean("native_view")&&(!importMode||liveMode);
                    audio.setVisibility(soundAvailable?View.VISIBLE:View.GONE);
                    if(!soundAvailable)audio.setChecked(false);
                    runtimeId=d.optString("runtime_id");workspace=id;revision=next;entry=nextEntry;provider=nextProvider;
                    if(first&&(entry==null||d.optBoolean("native_view")||getIntent().getBooleanExtra("render",false))&&d.optBoolean("has_runtime_view")&&!importMode)showRuntimeFrame();else if(changed&&!importMode&&!runtimeMode)loadEntry();else updateStatus();
                    if(autoShare.isChecked()&&!importMode&&share.isEnabled()&&SystemClock.elapsedRealtime()>=nextAutoCapture){
                        nextAutoCapture=SystemClock.elapsedRealtime()+3000;capture();
                    }
                    if(runtimeMode&&!busy)showRuntimeFrame();
                    ui.postDelayed(this,1600);
                });
            }catch(Exception ex){ui.post(()->{polling=false;if(!lifecycle.accepts(generation)){if(lifecycle.visible())ui.post(this);return;}workspace=null;loading=true;autoShare.setChecked(false);status.setText("Workspace closed. Return to Qpeo.");releaseImport();updateButtons();web.stopLoading();if(isInPictureInPictureMode())finish();});}
        });
    }};
    @Override protected void onStart(){super.onStart();lifecycle.start();stopped=false;if(web!=null)web.onResume();ui.removeCallbacks(poll);ui.post(poll);}
    @Override protected void onResume(){
        super.onResume();
        if(resumeOverlay){
            resumeOverlay=false;
            if(android.provider.Settings.canDrawOverlays(this)&&runtimeMode&&!liveMode)floatViewport();
        }
    }
    @Override protected void onPause(){autoShare.setChecked(false);super.onPause();}
    @Override protected void onStop(){lifecycle.stop();stopped=true;audio.setChecked(false);ui.removeCallbacks(poll);if(web!=null)web.onPause();super.onStop();}
    private void floatViewport(){
        if(workspace==null)return;
        if(runtimeMode&&!liveMode){
            try{
                if(!android.provider.Settings.canDrawOverlays(this)){
                    resumeOverlay=true;status.setText("Allow floating windows, then return to Preview.");
                    startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_OVERLAY_PERMISSION,Uri.parse("package:"+getPackageName())));
                }else RenderOverlay.open(getApplicationContext(),workspace,(id,job,next)->
                    new JSONObject(Python.getInstance().getModule("qpeo_android").callAttr("render_hud",id,job,next).toString()));
            }catch(RuntimeException ex){status.setText("Overlay unavailable. Check floating window access.");}
            return;
        }
        if(runtimeMode&&!freshLive)return;
        autoShare.setChecked(false);
        try{
            int width=imported==null?(canvasWidth>0?canvasWidth:web.getWidth()):imported.getWidth();
            int height=imported==null?(canvasHeight>0?canvasHeight:web.getHeight()):imported.getHeight();
            double ratio=width/(double)Math.max(1,height);
            Rational aspect=ratio<1.0/2.39?new Rational(9,21):ratio>2.39?new Rational(21,9):new Rational(width,height);
            if(!enterPictureInPictureMode(new PictureInPictureParams.Builder().setAspectRatio(aspect).build()))
                status.setText("Floating window unavailable. Use Android split-screen or stay in Preview.");
        }catch(IllegalStateException|IllegalArgumentException|SecurityException e){
            status.setText("Floating window unavailable. Use Android split-screen or stay in Preview.");
        }
    }
    @Override public void onPictureInPictureModeChanged(boolean pip,Configuration configuration){
        super.onPictureInPictureModeChanged(pip,configuration);
        int visible=pip?View.GONE:View.VISIBLE;
        topScroll.setVisibility(visible);bottomScroll.setVisibility(visible);runtimeFrame.setVisibility(visible);
        floating.setVisibility(!pip?View.VISIBLE:View.GONE);
        status.setVisibility(visible);autoShare.setVisibility(visible);autoShare.setChecked(false);
        // onPause does not stop observation. onStart/onStop own visibility,
        // including split-screen, PiP, screen-off and return.
        if(lifecycle.visible()){ui.removeCallbacks(poll);ui.post(poll);}
    }
    @Override protected void onDestroy(){lifecycle.destroy();stopped=true;soundGeneration++;soundWorker.shutdownNow();ui.removeCallbacksAndMessages(null);io.shutdownNow();releaseImport();if(web!=null){stage.removeView(web);web.destroy();}super.onDestroy();}
    private void releaseImport(){image.setImageDrawable(null);if(imported!=null){imported.recycle();imported=null;}}
    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request!=PICK_RENDER||result!=RESULT_OK||data==null||data.getData()==null)return;
        Uri uri=data.getData();busy=true;updateButtons();
        io.execute(()->{
            Bitmap bitmap=null;
            try{
                BitmapFactory.Options o=new BitmapFactory.Options();o.inJustDecodeBounds=true;
                try(InputStream in=getContentResolver().openInputStream(uri)){BitmapFactory.decodeStream(in,null,o);}
                if(o.outWidth<1||o.outHeight<1||o.outWidth>16384||o.outHeight>16384)throw new IOException("Unsupported image dimensions");
                o.inJustDecodeBounds=false;o.inSampleSize=1;while(Math.max(o.outWidth,o.outHeight)/o.inSampleSize>1800)o.inSampleSize*=2;
                try(InputStream in=getContentResolver().openInputStream(uri)){bitmap=BitmapFactory.decodeStream(in,null,o);}
            }catch(Exception|OutOfMemoryError ex){}
            final Bitmap decoded=bitmap;
            ui.post(()->{
                busy=false;if(isFinishing()||isDestroyed()){if(decoded!=null)decoded.recycle();return;}
                if(decoded==null){status.setText("Could not open image.");updateButtons();return;}
                autoShare.setChecked(false);frameNotice.setVisibility(View.GONE);releaseImport();imported=decoded;runtimeMode=false;importMode=true;loading=false;web.stopLoading();web.setVisibility(View.GONE);
                image.setImageBitmap(decoded);image.setVisibility(View.VISIBLE);updateStatus();
            });
        });
    }
    private void showRuntimeFrame(){
        if(workspace==null||busy||!lifecycle.visible())return;
        final String id=workspace;final long generation=lifecycle.token();runtimeMode=true;busy=true;updateButtons();autoShare.setChecked(false);
        io.execute(()->{
            Bitmap bmp=null;boolean live=false;String phase="waiting",description="Waiting for the current runtime frame.";
            try{
                JSONObject result=new JSONObject(python("visual_runtime_frame",id).toString());
                phase=result.optString("phase","waiting");
                if("ready".equals(phase)){
                    byte[] jpg=android.util.Base64.decode(result.getString("data"),android.util.Base64.DEFAULT);
                    bmp=BitmapFactory.decodeByteArray(jpg,0,jpg.length);
                    live=result.optBoolean("live");
                    description=(live?"Interactive project viewport · frame "+result.optInt("sequence")+" · ":"Runtime render · ")+result.getString("path")+(result.optBoolean("stale")?" · source changed":"");
                }else description=result.optString("reason",description);
            }catch(Exception|OutOfMemoryError ex){}
            final Bitmap frame=bmp;final String message=description;final String state=PreviewLifecycle.frameState(phase,live,frame!=null);
            ui.post(()->{
                busy=false;if(!lifecycle.accepts(generation)||isDestroyed()||!Objects.equals(id,workspace)){if(frame!=null)frame.recycle();return;}
                freshLive="live".equals(state);
                if("live".equals(state)||"render".equals(state)){
                    // A static render cannot substitute for a closed interactive session in PiP.
                    if("render".equals(state)&&isInPictureInPictureMode()){frame.recycle();finish();return;}
                    releaseImport();imported=frame;runtimeMode=true;liveMode="live".equals(state);importMode=true;loading=false;web.stopLoading();web.setVisibility(View.GONE);
                    image.setImageBitmap(frame);image.setVisibility(View.VISIBLE);
                    frameNotice.setVisibility(connected?View.GONE:View.VISIBLE);frameNotice.setText("AI connection interrupted · local view");
                }else if("closed".equals(state)){
                    liveMode=false;releaseImport();web.setVisibility(View.GONE);
                    frameNotice.setText(message);frameNotice.setVisibility(View.VISIBLE);
                    if(isInPictureInPictureMode()){finish();return;}
                }else{
                    // Retain the same last bitmap during transient capture failures.
                    // Explicitly mark it stale even when full controls are hidden in PiP.
                    frameNotice.setText("Waiting for a fresh viewport frame");frameNotice.setVisibility(View.VISIBLE);
                }
                status.setText(message+(connected?"":" · AI connection interrupted"));updateButtons();
            });
        });
    }
    private static Bitmap scaled(Bitmap b,int max){
        double scale=Math.min(1.0,max/(double)Math.max(b.getWidth(),b.getHeight()));
        return Bitmap.createScaledBitmap(b,Math.max(1,(int)(b.getWidth()*scale)),Math.max(1,(int)(b.getHeight()*scale)),true);
    }
    private void capture(){
        if(!share.isEnabled()||stopped)return;
        final String id=workspace,target=provider,kind=importMode?"imported_render":"web";final int rev=revision;
        busy=true;updateButtons();
        if(importMode){Bitmap copy=scaled(imported,900).copy(Bitmap.Config.ARGB_8888,false);publish(copy,id,target,rev,kind);return;}
        int[] point=new int[2];web.getLocationInWindow(point);
        int w=web.getWidth(),h=web.getHeight();
        if(w<1||h<1){busy=false;updateButtons();return;}
        double scale=Math.min(1.0,900.0/Math.max(w,h));
        Bitmap frame=Bitmap.createBitmap(Math.max(1,(int)(w*scale)),Math.max(1,(int)(h*scale)),Bitmap.Config.ARGB_8888);
        try{PixelCopy.request(getWindow(),new Rect(point[0],point[1],point[0]+w,point[1]+h),frame,result->{
            if(result==PixelCopy.SUCCESS&&!stopped&&rev==revision){publish(frame,id,target,rev,kind);}
            else{frame.recycle();busy=false;status.setText("Frame changed or was unavailable. Try sharing again.");updateButtons();}
        },ui);}catch(Exception ex){frame.recycle();busy=false;status.setText("Could not capture a rendered frame.");updateButtons();}
    }
    private void publish(Bitmap frame,String id,String target,int rev,String kind){
        io.execute(()->{
            Bitmap work=frame;boolean success=false;
            try{
                byte[] out=null;
                for(int size=900;size>=360;size-=135){
                    Bitmap next=scaled(work,size);if(next!=work){work.recycle();work=next;}
                    for(int quality:new int[]{82,65,48,33}){
                        ByteArrayOutputStream bytes=new ByteArrayOutputStream();work.compress(Bitmap.CompressFormat.JPEG,quality,bytes);
                        if(bytes.size()<=42000){out=bytes.toByteArray();break;}
                    }
                    if(out!=null)break;
                }
                if(out==null)throw new IOException("Frame exceeds transport budget");
                python("visual_publish",id,target,rev,kind,work.getWidth(),work.getHeight(),android.util.Base64.encodeToString(out,android.util.Base64.NO_WRAP));
                success=true;
            }catch(Exception ex){}finally{work.recycle();}
            final boolean shared=success;
            ui.post(()->{busy=false;if(!isDestroyed()){status.setText(shared?"Frame ready for the AI’s next preview request. Nothing is posted to chat.":"Frame was not shared. Refresh or check project access.");updateButtons();}});
        });
    }
}
