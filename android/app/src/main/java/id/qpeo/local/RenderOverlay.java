package id.qpeo.local;

import android.content.Context;
import android.graphics.*;
import android.os.*;
import android.util.Base64;
import android.view.*;
import android.widget.*;
import org.json.JSONObject;
import java.util.concurrent.*;

/** Local, owner-opened overlay. Never captures the display or forwards frames to a provider. */
final class RenderOverlay {
    interface Frames { JSONObject read(String workspace,String job,boolean advance) throws Exception; }
    private final Frames frames;
    static RenderOverlay current;
    private final WindowManager wm;
    private final WindowManager.LayoutParams pos;
    final LinearLayout panel;
    final TextView hud;
    final ImageView image;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService io=Executors.newSingleThreadExecutor();
    private final String workspace;
    private String selected="";
    private boolean advance;
    private final float scale;
    static void open(Context c,String workspace,Frames frames) {
        dismiss();
        current=new RenderOverlay(c,workspace,frames);
        current.refresh();
    }
    static void dismiss(){
        RenderOverlay view=current;
        if(view==null)return;
        current=null;
        view.ui.removeCallbacksAndMessages(null);
        view.io.shutdownNow();
        try{view.wm.removeViewImmediate(view.panel);}catch(IllegalArgumentException ignored){}
    }
    private int dp(int x){return Math.round(x*scale);}
    private RenderOverlay(Context c,String id,Frames frames){
        this.frames=frames;
        workspace=id;scale=c.getResources().getDisplayMetrics().density;
        wm=c.getSystemService(WindowManager.class);
        pos=new WindowManager.LayoutParams(dp(238),dp(275),WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
            WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE|WindowManager.LayoutParams.FLAG_SECURE,PixelFormat.TRANSLUCENT);
        pos.gravity=Gravity.TOP|Gravity.START;pos.y=dp(75);
        panel=new LinearLayout(c);panel.setOrientation(LinearLayout.VERTICAL);panel.setBackgroundColor(0xf5101b23);
        LinearLayout bar=new LinearLayout(c);
        hud=new TextView(c);hud.setTextColor(0xffb6ffdb);hud.setTextSize(12);hud.setText("Qpeo · waiting");hud.setGravity(Gravity.CENTER);
        bar.addView(hud,new LinearLayout.LayoutParams(0,dp(52),1));
        Button next=new Button(c);next.setText("⇄");next.setContentDescription("Next job");next.setOnClickListener(v->advance=true);
        Button close=new Button(c);close.setText("×");close.setContentDescription("Close");close.setOnClickListener(v->dismiss());
        bar.addView(next,dp(46),dp(48));bar.addView(close,dp(46),dp(48));panel.addView(bar);
        image=new ImageView(c);image.setScaleType(ImageView.ScaleType.FIT_CENTER);
        panel.addView(image,new LinearLayout.LayoutParams(-1,0,1));
        TextView grip=new TextView(c);grip.setText("Resize  ◢  ");grip.setGravity(Gravity.END);grip.setTextColor(Color.WHITE);
        panel.addView(grip,-1,dp(28));
        drag(hud,false);drag(grip,true);
        wm.addView(panel,pos);
    }
    private void drag(View target,boolean resize){
        target.setOnTouchListener(new View.OnTouchListener(){
            int x,y;
            public boolean onTouch(View v,MotionEvent e){
                int a=(int)e.getRawX(),b=(int)e.getRawY();
                if(e.getActionMasked()==MotionEvent.ACTION_MOVE){
                    if(resize){
                        pos.width=Math.max(dp(220),Math.min(v.getResources().getDisplayMetrics().widthPixels,pos.width+a-x));
                        pos.height=Math.max(dp(156),Math.min(v.getResources().getDisplayMetrics().heightPixels,pos.height+b-y));
                    }else{pos.x+=a-x;pos.y+=b-y;}
                    pos.x=Math.min(Math.max(0,pos.x),Math.max(0,v.getResources().getDisplayMetrics().widthPixels-pos.width));
                    pos.y=Math.min(Math.max(0,pos.y),Math.max(0,v.getResources().getDisplayMetrics().heightPixels-pos.height));
                    try{wm.updateViewLayout(panel,pos);}catch(IllegalArgumentException|SecurityException detached){dismiss();}
                }
                x=a;y=b;return true;
            }
        });
    }
    private void refresh(){
        if(current!=this)return;
        final String previous=selected;
        boolean rotate=advance;advance=false;
        io.execute(()->{
            try{
                JSONObject r=frames.read(workspace,previous,rotate);
                String job=r.getString("job"),progress=r.optString("progress");
                String[] parts=progress.split("/");
                if(parts.length==2 && parts[1].matches("[1-9][0-9]*"))
                    progress+=" "+Math.min(100,Math.round(100.0*Double.parseDouble(parts[0])/Double.parseDouble(parts[1])))+"%";
                String line=job.substring(0,8)+" · "+r.getString("state")+"\n"+progress+"  "+r.optInt("elapsed")+"s";
                byte[] bytes=r.isNull("frame")?null:Base64.decode(r.getString("frame"),Base64.DEFAULT);
                Bitmap frame=bytes==null?null:BitmapFactory.decodeByteArray(bytes,0,bytes.length);
                ui.post(()->{
                    if(current!=this)return;
                    if(!previous.equals(job))image.setImageDrawable(null);
                    selected=job;hud.setText(line);
                    if(frame!=null)image.setImageBitmap(frame);
                    ui.postDelayed(this::refresh,1200);
                });
            }catch(Exception e){ui.post(()->{if(current==this)dismiss();});}
        });
    }
}
