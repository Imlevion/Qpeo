package id.qpeo.local;

import android.accessibilityservice.AccessibilityService;
import android.app.AlertDialog;
import android.os.*;
import android.view.WindowManager;
import android.view.accessibility.*;
import android.widget.Toast;
import com.chaquo.python.Python;
import org.json.JSONObject;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

/** Only active after an explicit project handoff. No click, send or clipboard reads. */
public final class NativeChat extends AccessibilityService {
    static NativeChat live;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private String pkg,tag,draft,origin,approved;
    private boolean busy;
    private int left,window;
    private AlertDialog approval;
    private final Runnable retry=this::scan;
    private final Runnable lease=new Runnable(){
        public void run(){
            if(tag==null)return;
            if(!busy&&!valid()){clear();return;}
            ui.postDelayed(this,1000);
        }
    };
    protected void onServiceConnected(){live=this;}
    public void onDestroy(){clear();if(live==this)live=null;worker.shutdown();super.onDestroy();}
    public void onInterrupt(){clear();}
    private void clear(){
        tag=null;draft=null;origin=null;approved=null;busy=false;
        ui.removeCallbacks(lease);ui.removeCallbacks(retry);
        if(approval!=null){approval.dismiss();approval=null;}
    }
    void arm(String provider,String key){
        if(key.equals(tag))return;
        clear();pkg=ProviderDestination.appPackage(provider);tag=key;lease.run();
    }
    private boolean valid(){
        try{return tag!=null && Python.getInstance().getModule("qpeo_android").callAttr("chat_live",tag).toBoolean();}
        catch(Exception ex){return false;}
    }
    private boolean matches(CharSequence name){
        return pkg!=null&&(pkg.equals(name==null?"":name.toString())||
            ("com.google.android.apps.bard".equals(pkg)&&"com.google.android.googlequicksearchbox".equals(String.valueOf(name))));
    }
    public void onAccessibilityEvent(AccessibilityEvent e){
        if(tag==null||busy||approval!=null||!matches(e.getPackageName()))return;
        ui.removeCallbacks(retry);ui.postDelayed(retry,200);
    }
    private String parse(CharSequence text){
        if(text==null||text.length()>16200)return null;
        String s=text.toString().trim(),prefix="QP"+(draft==null?tag:origin)+" ";
        if(!s.startsWith(prefix)||!s.endsWith(" ENDQP"))return null;
        String body=s.substring(prefix.length(),s.length()-6).trim();
        return body.startsWith("{")&&body.endsWith("}")?body:null;
    }
    private String find(AccessibilityNodeInfo n,int depth){
        if(n==null||depth>65||--left<0||n.isPassword()||n.isEditable())return null;
        if(n.isVisibleToUser()&&matches(n.getPackageName())){
            String s=parse(n.getText());
            if(s==null)s=parse(n.getContentDescription());
            if(s!=null)return s;
        }
        for(int i=0;i<n.getChildCount()&&left>0;i++){
            String s=find(n.getChild(i),depth+1);
            if(s!=null)return s;
        }
        return null;
    }
    private void scan(){
        if(tag==null||busy||approval!=null||!valid())return;
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root==null||!matches(root.getPackageName()))return;
        if(draft==null){
            left=1000;
            String op=find(root,0);
            if(op!=null){window=root.getWindowId();review(op);}
            return;
        }
        if(window!=root.getWindowId())return;
        // A provider may reuse the same window for different conversations.
        left=1000;
        if(!approved.equals(find(root,0)))return;
        AccessibilityNodeInfo f=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if(f==null||!f.refresh()||!matches(f.getPackageName())||!f.isVisibleToUser()||
            !f.isEditable()||f.isPassword()||!f.isFocused()||!f.isEnabled()||f.getWindowId()!=window)return;
        if(!f.isShowingHintText()&&f.getText()!=null&&f.getText().length()>0)return;
        Bundle b=new Bundle();
        b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,draft);
        if(f.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,b)){draft=null;approved=null;origin=null;}
    }
    private void review(String raw){
        final String key=tag;
        AlertDialog box=new AlertDialog.Builder(this,android.R.style.Theme_Material_Dialog_Alert)
            .setTitle("Qpeo • Jalankan di proyek aktif?")
            .setMessage("Periksa seluruh perintah. Hasil akan diisi ke draf chat ini. Jangan pindah chat.\n\n"+raw)
            .setNegativeButton("Hentikan pembacaan",(d,i)->clear())
            .setPositiveButton("Jalankan",(d,i)->{
                approval=null;
                if(!key.equals(tag)||!valid())return;
                busy=true;
                worker.execute(()->execute(key,raw));
            }).create();
        box.setCancelable(false);
        box.getWindow().setType(WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY);
        approval=box;
        try{box.show();box.getButton(-1).setFilterTouchesWhenObscured(true);}
        catch(RuntimeException ex){clear();note("Buka kembali sesi dari Qpeo");}
    }
    private void execute(String key,String raw){
        try{
            JSONObject data=new JSONObject(Python.getInstance().getModule("qpeo_android")
                    .callAttr("chat_call",key,raw).toString());
            String next=data.getString("tag"),result=data.getString("draft");
            ui.post(()->{
                if(!key.equals(tag))return;
                origin=key;approved=raw;tag=next;draft=result;busy=false;
                note("Qpeo • Pastikan perintah terlihat. Ketuk kolom kosong dan tinjau draf.");
                ui.postDelayed(retry,350);
            });
        }catch(Exception ex){
            ui.post(()->{if(key.equals(tag)){clear();note("Sesi berubah. Buka kembali dari Qpeo.");}});
        }
    }
    private void note(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
}
