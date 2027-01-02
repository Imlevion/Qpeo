package id.qpeo.probe;
import android.app.Activity;
import android.content.*;
import android.os.*;
import android.widget.*;
import android.view.*;
import android.graphics.Color;
public class Main extends Activity {
 TextView status;
 int dp(int n){return (int)(n*getResources().getDisplayMetrics().density);}
 TextView label(LinearLayout l,String s,int sp){
  TextView t=new TextView(this);t.setText(s);t.setTextSize(sp);t.setTextColor(Color.WHITE);t.setPadding(0,dp(9),0,dp(9));l.addView(t);return t;
 }
 void button(LinearLayout l,String s,View.OnClickListener action){
  Button b=new Button(this);b.setText(s);b.setAllCaps(false);b.setOnClickListener(action);l.addView(b,-1,dp(56));
 }
 public void onCreate(Bundle state){
  super.onCreate(state);
  ScrollView scroll=new ScrollView(this);scroll.setBackgroundColor(0xff101725);
  LinearLayout l=new LinearLayout(this); l.setOrientation(1);l.setPadding(dp(22),dp(52),dp(22),dp(50));scroll.addView(l);
  label(l,"QPEO   /   NATIVE TEST     02",14).setTextColor(0xff80e1cc);
  label(l,"Uji baca & isi draf",27);
  status=label(l,"",17);status.setTextColor(0xff80e1cc);
  label(l,"Aksesibilitas bisa membaca layar. Tes ini hanya mencari kode sekali pakai di aplikasi pilihanmu selama 90 detik. Tanpa internet, tanpa menyimpan chat, tanpa menekan Kirim.",16);
  button(l,"1   Buka Aksesibilitas",v->startActivity(new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS)));
  label(l,"2   Aktifkan Qpeo Native Test 2, kembali, lalu pilih aplikasi. Prompt uji akan disalin.",16);
  for(String name:new String[]{"Claude","ChatGPT","Gemini"})button(l,"Salin prompt • "+name,v->{
   if(Probe.live==null){status.setText("Aktifkan layanan dulu.");return;}
   String code=Probe.live.arm(name);
   getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Qpeo","Balas hanya dengan QP diikuti "+code+" tanpa spasi atau tanda baca."));
   refresh();
  });
  label(l,"3   Buka chat baru di aplikasi pilihanmu. Tempel dan kirim prompt. Setelah AI menjawab, ketuk kolom pesan kosong. Draf QPEO OK berarti berhasil. Hapus draf dan matikan layanan setelah tes.",16);
  
  button(l,"Hentikan dan nonaktifkan layanan",v->{if(Probe.live!=null){Probe.live.stop();Probe.live.disableSelf();}refresh();});
  setContentView(scroll);
 }
 void refresh(){status.setText(Probe.live==null?"Layanan nonaktif":Probe.live.report());}
 final Runnable tick=new Runnable(){public void run(){refresh();status.postDelayed(this,500);}};
 protected void onResume(){super.onResume();tick.run();}
 protected void onPause(){status.removeCallbacks(tick);super.onPause();}
}