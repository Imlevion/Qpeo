package id.qpeo.probe;
import android.accessibilityservice.AccessibilityService;
import android.view.accessibility.*;
import android.os.*;
public class Probe extends AccessibilityService {
 static Probe live;
 String target="",marker="",status="Siap";
 long until;
 int events,window=-1;
 boolean seen;
 final Runnable retry=()->scan();

 final Handler handler=new Handler(Looper.getMainLooper());
 final Runnable expire=()->{until=0;marker="";status="Waktu habis • "+status;};
 protected void onServiceConnected(){live=this;}
 public void onInterrupt(){stop();}
 public void onDestroy(){stop();if(live==this)live=null;super.onDestroy();}
 void stop(){handler.removeCallbacks(expire);handler.removeCallbacks(retry);until=0;marker="";status="Berhenti";}
 String report(){if(until!=0 && SystemClock.elapsedRealtime()>=until)expire.run();return target+" • "+events+" event"+(until==0?"":" • "+Math.max(0,(until-SystemClock.elapsedRealtime()+999)/1000)+" dtk")+"\n"+status;}
 String arm(String app){
  stop();target=app;events=0;seen=false;window=-1;
  String code=String.valueOf(100000+new java.security.SecureRandom().nextInt(900000));
  marker="QP"+code;until=SystemClock.elapsedRealtime()+90000;handler.postDelayed(expire,90000);
  status="Prompt disalin • menunggu "+app;return code;
 }
 boolean matches(CharSequence name){
  if(name==null)return false;
  String p=name.toString();
  if(target.equals("Claude"))return p.equals("com.anthropic.claude");
  if(target.equals("ChatGPT"))return p.equals("com.openai.chatgpt");
  return target.equals("Gemini")&&(p.equals("com.google.android.apps.bard")||p.equals("com.google.android.googlequicksearchbox"));
 }
 boolean hit(CharSequence c){return c!=null&&c.toString().replace("\u200b","").contains(marker);}
 int left;
 boolean find(AccessibilityNodeInfo node,int depth){
  if(node==null||depth>65||--left<0||node.isPassword())return false;
  if(matches(node.getPackageName())&&node.isVisibleToUser()&&!node.isEditable()&&!node.isPassword()&&(hit(node.getText())||hit(node.getContentDescription())))return true;
  for(int i=0;i<node.getChildCount()&&left>0;i++)if(find(node.getChild(i),depth+1))return true;
  return false;
 }
 public void onAccessibilityEvent(AccessibilityEvent e){
  if(until==0||SystemClock.elapsedRealtime()>=until||!matches(e.getPackageName()))return;
  events++;
  handler.removeCallbacks(retry);
  scan();
  if(until!=0)handler.postDelayed(retry,350);
 }
 void scan(){
  if(until==0||SystemClock.elapsedRealtime()>=until)return;
  AccessibilityNodeInfo root=getRootInActiveWindow();
  if(root==null||!matches(root.getPackageName())){if(!seen)status="Aplikasi terdeteksi • layar belum tersedia";return;}
  if(window!=root.getWindowId()){seen=false;window=root.getWindowId();}
  left=1200;
  if(!seen)seen=find(root,0);
  if(!seen){status="Aplikasi terdeteksi • kode belum terbaca";return;}
  status="Kode terbaca • ketuk kolom pesan kosong";
  AccessibilityNodeInfo f=root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
  if(f==null)return;
  if(!f.refresh()||!matches(f.getPackageName())||!f.isVisibleToUser()||!f.isEditable()||f.isPassword()||!f.isFocused()||!f.isEnabled()||f.getWindowId()!=window){status="Kode terbaca • fokus belum di kolom yang bisa diisi";return;}
  if(!f.isShowingHintText()&&f.getText()!=null&&f.getText().length()>0){status="Kode terbaca • kolom dianggap berisi";return;}
  if(SystemClock.elapsedRealtime()>=until)return;
  String reply="QPEO OK • "+marker;
  stop();
  Bundle b=new Bundle();b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE,reply);
  status=f.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT,b)?"Perintah isi diterima • cek draf":"Kode terbaca • aplikasi menolak isi draf";
 }
}