package id.qpeo.local;

import android.accessibilityservice.AccessibilityService;
import android.graphics.Rect;
import android.os.*;

import android.view.accessibility.*;
import android.widget.Toast;
import com.chaquo.python.Python;
import org.json.JSONObject;
import java.util.concurrent.Executors;
import java.util.concurrent.ExecutorService;

/** Only active after an explicit project handoff. Only the exact generated draft may be sent. */
public final class NativeChat extends AccessibilityService {
    static NativeChat live;
    private final Handler ui=new Handler(Looper.getMainLooper());
    private final ExecutorService worker=Executors.newSingleThreadExecutor();
    private String pkg,tag,draft,origin,approved;
    private boolean busy;
    private int left,window;
    private boolean inserted, warned;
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
        inserted=false;warned=false;window=-1;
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
        if(tag==null||busy||!matches(e.getPackageName()))return;
        ui.removeCallbacks(retry);ui.postDelayed(retry,200);
    }
    private String parse(CharSequence text){
        if(text==null||text.length()>16200)return null;
        String s=text.toString().trim(),prefix="QP"+(draft==null?tag:origin)+" ";
        if(s.length()<prefix.length()+8||!s.startsWith(prefix)||!s.endsWith(" ENDQP"))return null;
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
    private AccessibilityNodeInfo input,send;
    private int inputs,buttons;
    private boolean sendLabel(CharSequence label){
        if(label==null)return false;
        String v=label.toString().trim().toLowerCase(java.util.Locale.ROOT);
        return v.equals("send")||v.equals("send message")||v.equals("send prompt")||
            v.equals("send text")||v.equals("kirim")||v.equals("kirim pesan")||v.equals("kirim prompt");
    }
    private void controls(AccessibilityNodeInfo n,int depth){
        if(n==null||depth>65||--left<0||n.isPassword())return;
        if(n.isVisibleToUser()&&matches(n.getPackageName())&&n.isEnabled()&&n.getWindowId()==window){
            if(n.isEditable()){
                input=n;inputs++;return;
            }
            if(sendLabel(n.getContentDescription())||sendLabel(n.getText())){
                AccessibilityNodeInfo b=n;
                for(int i=0;i<2&&b!=null&&!b.isClickable();i++)b=b.getParent();
                if(b!=null&&b.isClickable()&&b.isVisibleToUser()&&b.isEnabled()&&!b.isEditable()
                        &&matches(b.getPackageName())&&b.getWindowId()==window&&!b.equals(send)){
                    send=b;buttons++;
                }
            }
        }
        for(int i=0;i<n.getChildCount()&&left>0;i++)controls(n.getChild(i),depth+1);
    }
    private void scan(){
        if(tag==null||busy||!valid())return;
        android.app.KeyguardManager lock=getSystemService(android.app.KeyguardManager.class);
        if(lock==null||lock.isDeviceLocked())return;
        AccessibilityNodeInfo root=getRootInActiveWindow();
        if(root==null||!matches(root.getPackageName())||(window!=-1&&root.getWindowId()!=window))return;
        left=1400;
        String op=find(root,0);
        if(op==null&&draft!=null&&inserted){
            // If the user sent manually, accept only the next unique reply.
            String saved=origin;origin=tag;left=1400;
            op=find(root,0);origin=saved;
            if(op!=null){draft=null;approved=null;origin=null;inserted=false;}
        }
        if(op==null)return;
        if(draft==null){
            window=root.getWindowId();
            final String key=tag;
            busy=true;
            final String request=op;worker.execute(()->execute(key,request));
            return;
        }
        if(!op.equals(approved))return;
        input=null;send=null;inputs=0;buttons=0;left=1400;
        controls(root,0);
        if(left<=0||inputs!=1||!input.refresh()||input.isPassword()||!input.isEditable()||
                !input.isVisibleToUser()||!matches(input.getPackageName()))return;
        CharSequence value=input.getText();
        if(!inserted){
            if(!input.isShowingHintText()&&value!=null&&value.length()>0)return;
            Bundle b=new Bundle();
            b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,draft);
            inserted=input.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,b);
            if(inserted)ui.postDelayed(retry,350);
            else warn();
            return;
        }
        if(value==null||!draft.contentEquals(value)||input.isShowingHintText())return;
        if(buttons!=1||!send.refresh()||!send.isEnabled()||!send.isVisibleToUser()){warn();return;}
        Rect a=new Rect(),b=new Rect();
        input.getBoundsInScreen(a);send.getBoundsInScreen(b);
        if(a.isEmpty()||b.isEmpty()||b.bottom<a.top-b.height()||b.top>a.bottom+b.height()*2){warn();return;}
        if(!valid()||!input.refresh()||!draft.equals(String.valueOf(input.getText())))return;
        // Consume before tapping. Never replay a click after an uncertain result.
        draft=null;approved=null;origin=null;inserted=false;
        if(!send.performAction(AccessibilityNodeInfo.ACTION_CLICK))warn();
    }
    private void warn(){
        if(!warned)note("Qpeo • Periksa kolom pesan. Kirim manual jika tombol tidak terdeteksi.");
        warned=true;
    }
    private void execute(String key,String raw){
        try{
            JSONObject data=new JSONObject(Python.getInstance().getModule("qpeo_android")
                    .callAttr("chat_call",key,raw).toString());
            String next=data.getString("tag"),result=data.getString("draft");
            ui.post(()->{
                if(!key.equals(tag))return;
                origin=key;approved=raw;tag=next;draft=result;busy=false;
                warned=false;inserted=false;
                ui.postDelayed(retry,350);
            });
        }catch(Exception ex){
            ui.post(()->{if(key.equals(tag)){clear();note("Sesi berubah. Buka kembali dari Qpeo.");}});
        }
    }
    private void note(String s){Toast.makeText(this,s,Toast.LENGTH_LONG).show();}
}
