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
    private final Runnable refresh=new Runnable(){public void run(){
        if(status!=null){
            if(importFeedback!=null&&!lastImportResult.contentEquals(importFeedback.getText()))importFeedback.setText(lastImportResult);
            status.setText((RunnerLaunch.installed(SetupActivity.this)?"Linux image installed":"No Linux image installed")+"\n"+(RunnerLaunch.binaries(SetupActivity.this)?"Native loader present":"Native loader missing")+"\n"+RuntimeService.state);
            startButton.setEnabled(!importing&&RunnerLaunch.installed(SetupActivity.this)&&RunnerLaunch.binaries(SetupActivity.this)&&RuntimeService.pairing==null);
            connect.setEnabled(RuntimeService.pairing!=null);importButton.setEnabled(!importing&&!RunnerLaunch.installed(SetupActivity.this));
        }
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
        LinearLayout l=new LinearLayout(this);l.setOrientation(LinearLayout.VERTICAL);l.setPadding(24,24,24,24);
        TextView heading=new TextView(this);heading.setText("Local Linux runtime");heading.setTextSize(25);l.addView(heading);
        TextView note=new TextView(this);note.setText("Dedicated Qpeo runtime UID. No provider credentials or shared storage. Use only a verified Linux image. Native execution is trusted within this environment.");l.addView(note);
        status=new TextView(this);l.addView(status);
        importFeedback=new TextView(this);importFeedback.setTextIsSelectable(true);importFeedback.setText(lastImportResult);l.addView(importFeedback);
        Button copyDiagnostic=new Button(this);copyDiagnostic.setText("Copy import diagnostic");l.addView(copyDiagnostic);
        copyDiagnostic.setOnClickListener(v->{if(!lastImportResult.isEmpty()){
            android.content.ClipboardManager clipboard=(android.content.ClipboardManager)getSystemService(CLIPBOARD_SERVICE);
            clipboard.setPrimaryClip(ClipData.newPlainText("Qpeo import diagnostic",lastImportResult));
        }});
        digest=new EditText(this);digest.setHint("Trusted rootfs SHA-256");digest.setSingleLine();digest.setSaveEnabled(false);String pinned=packagedChecksum();if(pinned!=null){digest.setText(pinned);digest.setEnabled(false);}l.addView(digest);
        importButton=new Button(this);importButton.setText("Import verified Linux image");l.addView(importButton);
        importButton.setOnClickListener(v->{if(!digest.getText().toString().trim().matches("[a-fA-F0-9]{64}")){Toast.makeText(this,"Enter the published checksum first.",Toast.LENGTH_LONG).show();return;}
            Intent i=new Intent(Intent.ACTION_OPEN_DOCUMENT);i.setType("*/*");i.addCategory(Intent.CATEGORY_OPENABLE);startActivityForResult(i,1);});
        startButton=new Button(this);startButton.setText("Start local runtime");l.addView(startButton);
        startButton.setOnClickListener(v->startForegroundService(new Intent(this,RuntimeService.class)));
        stopButton=new Button(this);stopButton.setText("Stop runtime");l.addView(stopButton);stopButton.setOnClickListener(v->stopService(new Intent(this,RuntimeService.class)));
        connect=new Button(this);connect.setText("Connect to Qpeo");l.addView(connect);
        connect.setOnClickListener(v->{String key=RuntimeService.pairing;if(key!=null&&callerTrusted()){setResult(RESULT_OK,new Intent().putExtra("pairing",key));finish();}});
        ScrollView scroll=new ScrollView(this);scroll.addView(l);setContentView(scroll);handler.post(refresh);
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
            }catch(Exception e){lastImportResult="Image rejected: "+e.getClass().getSimpleName()+": "+String.valueOf(e.getMessage());runOnUiThread(()->importFeedback.setText(lastImportResult));}
            finally{importing=false;}
        },"qpeo-rootfs-import").start();
    }
    @Override protected void onDestroy(){handler.removeCallbacks(refresh);super.onDestroy();}
}
