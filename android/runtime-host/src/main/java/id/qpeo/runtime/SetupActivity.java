package id.qpeo.runtime;
import android.app.*;
import android.content.*;
import android.content.pm.PackageManager;
import android.os.*;
import android.view.*;
import android.widget.*;
import java.io.*;

public final class SetupActivity extends Activity {
    private final Handler handler=new Handler(Looper.getMainLooper());
    private TextView status,importFeedback; private Button connect,importButton,startButton,stopButton; private EditText digest;
    private static volatile boolean importing;
    private static volatile String lastImportResult="";
    private boolean id;
    private Button copyDiagnostic;
    private String words(String en,String local){return id?local:en;}
    private int dp(int value){return Math.round(value*getResources().getDisplayMetrics().density);}
    private android.graphics.drawable.GradientDrawable shape(int color,int radius){
        android.graphics.drawable.GradientDrawable bg=new android.graphics.drawable.GradientDrawable();
        bg.setColor(color);bg.setCornerRadius(dp(radius));return bg;
    }
    private void decorate(Button button,int color){
        button.setBackground(new android.graphics.drawable.RippleDrawable(android.content.res.ColorStateList.valueOf(0x32134b50),shape(color,16),null));
        button.setTextColor(0xff133e51);button.setTextSize(16);button.setAllCaps(false);button.setTypeface(null,1);
        button.setPadding(dp(14),dp(14),dp(14),dp(14));button.setMinHeight(dp(52));button.setStateListAnimator(null);
        ((LinearLayout.LayoutParams)button.getLayoutParams()).topMargin=dp(14);
    }
    private final Runnable refresh=new Runnable(){public void run(){
        boolean installed=RunnerLaunch.installed(SetupActivity.this),ready=RuntimeService.pairing!=null;
        boolean available=RunnerLaunch.binaries(SetupActivity.this),starting=RuntimeService.state.startsWith("Starting");
        String hint=!available?words("Reinstall the matching Qpeo Runtime APK. Your Linux files can stay.","Pasang ulang APK Qpeo Runtime yang sesuai. File Linux tetap bisa dipakai."):
            importing?words("Checking the download and preparing Linux…","Memeriksa file dan menyiapkan Linux…"):
            !installed?words("Choose qpeo-debian-arm64.tar.gz from Downloads. Leave it compressed. You only do this once.","Pilih qpeo-debian-arm64.tar.gz di Unduhan. Biarkan tetap terkompresi. Cukup sekali."):
            ready?words("Linux is running. Return to Qpeo to allow it for your project.","Linux menyala. Kembali ke Qpeo untuk memberi izin pada proyekmu."):
            starting?words("Starting Linux…","Menyalakan Linux…"):
            words("Linux is installed. Start it when you need desktop tools.","Linux sudah terpasang. Nyalakan saat perlu alat desktop.");
        if(!hint.contentEquals(status.getText()))status.setText(hint);
        importButton.setVisibility(available&&!installed&&!importing?View.VISIBLE:View.GONE);
        digest.setVisibility(importButton.getVisibility()==View.VISIBLE&&digest.isEnabled()?View.VISIBLE:View.GONE);
        startButton.setVisibility(available&&installed&&!ready&&!starting&&!importing?View.VISIBLE:View.GONE);
        connect.setVisibility(ready?View.VISIBLE:View.GONE);stopButton.setVisibility(ready?View.VISIBLE:View.GONE);
        String issue=!installed&&!importing?lastImportResult:"";
        if(RuntimeService.state.contains("failed")||RuntimeService.state.startsWith("Runtime exited"))issue=RuntimeService.state;
        importFeedback.setVisibility(issue.isEmpty()?View.GONE:View.VISIBLE);copyDiagnostic.setVisibility(importFeedback.getVisibility());
        if(!issue.contentEquals(importFeedback.getText()))importFeedback.setText(issue);
        handler.postDelayed(this,400);
    }};
    private boolean callerTrusted(){
        String p=getCallingPackage();
        if(!"id.qpeo.app".equals(p))return false;
        try{return getPackageManager().checkSignatures(getPackageName(),p)==PackageManager.SIGNATURE_MATCH
             &&getPackageManager().getApplicationInfo(p,0).uid!=android.os.Process.myUid();}
        catch(Exception e){return false;}
    }
    private String packagedChecksum(){
        // Release workflow inserts the checksum of the exact CI-tested image.
        // Developer builds can still import a separately trusted SHA-256.
        try(BufferedReader r=new BufferedReader(new InputStreamReader(getAssets().open("qpeo-rootfs.sha256"),java.nio.charset.StandardCharsets.US_ASCII))){
            String line=r.readLine();if(line!=null&&line.trim().matches("[a-fA-F0-9]{64}"))return line.trim();
        }catch(IOException ignored){}
        return null;
    }
    @Override public void onCreate(Bundle b){
        super.onCreate(b);if(!callerTrusted()){finish();return;}
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        id=getIntent().getBooleanExtra("idLanguage",false);
        getWindow().setStatusBarColor(0xff133e51);getWindow().setNavigationBarColor(0xff133e51);
        LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);
        l.setPadding(dp(22),dp(28),dp(22),dp(24));l.setBackground(shape(0xfffffae9,26));
        TextView tag=new TextView(this);tag.setText("QPEO   /   RUNTIME");tag.setLetterSpacing(.13f);tag.setTypeface(null,1);tag.setTextColor(0xff086763);tag.setTextSize(12);l.addView(tag);
        TextView heading=new TextView(this);heading.setText(words("Linux on your phone","Linux di HP kamu"));heading.setTextSize(26);heading.setTextColor(0xff133e51);heading.setTypeface(null,1);heading.setPadding(0,dp(9),0,dp(20));l.addView(heading);
        status=new TextView(this);status.setTextColor(0xff12554e);status.setTextSize(16);status.setLineSpacing(dp(3),1);
        status.setBackground(shape(0xffdbf4e9,16));status.setPadding(dp(16),dp(16),dp(16),dp(16));l.addView(status);
        importFeedback=new TextView(this);importFeedback.setTextIsSelectable(true);importFeedback.setTextColor(0xff913d28);importFeedback.setPadding(0,dp(16),0,0);l.addView(importFeedback);
        copyDiagnostic=new Button(this);copyDiagnostic.setText(words("Copy error details","Salin detail masalah"));l.addView(copyDiagnostic);
        copyDiagnostic.setOnClickListener(v->{if(importFeedback.length()>0){
            android.content.ClipboardManager clipboard=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
            clipboard.setPrimaryClip(ClipData.newPlainText("Qpeo import diagnostic",importFeedback.getText()));
        }});
        digest=new EditText(this);digest.setHint("Trusted rootfs SHA-256");digest.setSingleLine();digest.setSaveEnabled(false);String pinned=packagedChecksum();if(pinned!=null){digest.setText(pinned);digest.setEnabled(false);}l.addView(digest);
        importButton=new Button(this);importButton.setText(words("Choose Linux file","Pilih file Linux"));l.addView(importButton);
        importButton.setOnClickListener(v->{if(!digest.getText().toString().trim().matches("[a-fA-F0-9]{64}")){Toast.makeText(this,"Enter the published checksum first.",Toast.LENGTH_LONG).show();return;}
            Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.setType("*/*");i.addCategory(Intent.CATEGORY_OPENABLE);startActivityForResult(i,1);});
        startButton=new Button(this);startButton.setText(words("Start Linux","Nyalakan Linux"));l.addView(startButton);
        startButton.setOnClickListener(v->startForegroundService(new Intent(this,RuntimeService.class)));
        stopButton=new Button(this);stopButton.setText(words("Stop Linux","Matikan Linux"));l.addView(stopButton);stopButton.setOnClickListener(v->stopService(new Intent(this,RuntimeService.class)));
        connect=new Button(this);connect.setText(words("Connect to Qpeo","Hubungkan ke Qpeo"));l.addView(connect);
        connect.setOnClickListener(v->{String key=RuntimeService.pairing;if(key!=null&&callerTrusted()){setResult(RESULT_OK,new Intent().putExtra("pairing",key));finish();}});
        l.removeView(stopButton);l.addView(stopButton);
        for(Button control:new Button[]{importButton,startButton,connect})decorate(control,0xffffc548);
        decorate(copyDiagnostic,0xffe6eee9);decorate(stopButton,0xfff8e4d8);
        TextView note=new TextView(this);note.setText(words("Only run code you trust. It can use the network and files inside Linux. Stopping Linux interrupts running tasks.","Jalankan kode tepercaya saja. Kode bisa memakai jaringan dan file di dalam Linux. Mematikan Linux menghentikan tugas yang berjalan."));
        note.setTextColor(0xff506967);note.setTextSize(14);note.setPadding(0,dp(20),0,0);l.addView(note);
        ScrollView scroll=new ScrollView(this);scroll.setBackgroundColor(0xff133e51);
        int x=Math.max(dp(16),(getResources().getDisplayMetrics().widthPixels-dp(520))/2);
        scroll.setPadding(x,dp(50),x,dp(48));scroll.addView(l);setContentView(scroll);refresh.run();
    }
    @Override protected void onActivityResult(int r,int result,Intent data){
        super.onActivityResult(r,result,data);if(r!=1||result!=RESULT_OK||data==null||data.getData()==null||importing)return;
        String sha=digest.getText().toString().trim();importing=true;lastImportResult="Reading, verifying and extracting Linux image…";importFeedback.setText(lastImportResult);
        new Thread(()->{
            try(InputStream in=getContentResolver().openInputStream(data.getData())){
                if(in==null)throw new IOException("No image");
                RootfsInstaller.extract(in,RunnerLaunch.base(this),sha);
                lastImportResult="Verified image installed";
                runOnUiThread(()->importFeedback.setText(lastImportResult));
            }catch(Exception e){lastImportResult=words("Could not install Linux. Check the archive and available storage. ","Linux gagal dipasang. Periksa arsip dan ruang kosong. ")+String.valueOf(e.getMessage());runOnUiThread(()->importFeedback.setText(lastImportResult));}
            finally{importing=false;}
        },"qpeo-rootfs-import").start();
    }
    @Override protected void onDestroy(){handler.removeCallbacks(refresh);super.onDestroy();}
}
