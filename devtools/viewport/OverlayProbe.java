package id.qpeo.local;

import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.BitmapDrawable;
import android.os.*;
import android.util.Base64;
import android.view.*;
import java.io.ByteArrayOutputStream;
import java.util.concurrent.*;
import org.json.JSONObject;

public final class OverlayProbe {
    static void ui(Runnable action) throws Exception {
        FutureTask<Void> task=new FutureTask<>(action,null);
        new Handler(Looper.getMainLooper()).post(task);
        task.get(6,TimeUnit.SECONDS);
    }
    static void drag(View v,int dx,int dy){
        long now=SystemClock.uptimeMillis();
        for(int action:new int[]{0,2,1}){
            MotionEvent e=MotionEvent.obtain(now,now,action,action==0?1:1+dx,action==0?1:1+dy,0);
            v.dispatchTouchEvent(e);e.recycle();
        }
    }
    static void expect(boolean second)throws Exception{
        long end=SystemClock.elapsedRealtime()+8000;
        while(SystemClock.elapsedRealtime()<end){
            boolean[] ok={false};
            ui(()->{
                RenderOverlay o=RenderOverlay.current;
                if(o==null)throw new AssertionError("Window lost");
                if(o.image.getDrawable()==null)return;
                int rgb=((BitmapDrawable)o.image.getDrawable()).getBitmap().getPixel(3,3);
                ok[0]=o.panel.isShown() && (second?Color.green(rgb):Color.red(rgb))>200
                    && o.hud.getText().toString().contains(second?"80%":"20%");
            });
            if(ok[0])return;
            SystemClock.sleep(150);
        }
        throw new AssertionError("Frame or HUD missing");
    }
    public static void check(Context c)throws Exception{
        JSONObject stats=DevicePressure.read(c);
        if(stats.getInt("cores")<=0||stats.getInt("total")<=0||stats.getInt("available")<0||
            stats.getInt("threshold_mb")<=0||stats.getInt("thermal_status")<0)
            throw new AssertionError("Invalid pressure snapshot "+stats);
        android.util.Log.i("QpeoCheck","PRESSURE_PASS "+stats);
        ui(()->RenderOverlay.open(c,"fixture",(workspace,job,next)->{
            boolean second=next||job.startsWith("b");
            Bitmap b=Bitmap.createBitmap(24,24,Bitmap.Config.ARGB_8888);
            b.eraseColor(second?Color.GREEN:Color.RED);
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            b.compress(Bitmap.CompressFormat.JPEG,90,out);b.recycle();
            return new JSONObject().put("job",second?"bbbbbbbb00000000":"aaaaaaaa00000000")
                .put("state","running").put("progress",second?"120/150":"30/150")
                .put("frame",Base64.encodeToString(out.toByteArray(),Base64.NO_WRAP));
        }));
        expect(false);
        ui(()->{
            RenderOverlay o=RenderOverlay.current;
            WindowManager.LayoutParams p=(WindowManager.LayoutParams)o.panel.getLayoutParams();
            if(p.type!=WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY ||
                (p.flags&WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE)==0)throw new AssertionError("Window flags");
            int h=p.height,x=p.x;
            drag(o.hud,24,16);drag(o.panel.getChildAt(2),0,-32);
            if(p.height>=h||p.x==x)throw new AssertionError("Gesture ignored");
            ((ViewGroup)o.panel.getChildAt(0)).getChildAt(1).performClick();
        });
        expect(true);
        ui(()->{
            RenderOverlay o=RenderOverlay.current;
            ((ViewGroup)o.panel.getChildAt(0)).getChildAt(2).performClick();
            if(o.panel.isAttachedToWindow()||RenderOverlay.current!=null)throw new AssertionError("Close failed");
        });
        android.util.Log.i("QpeoCheck","OVERLAY_PASS frame HUD switch move resize close");
    }
}
