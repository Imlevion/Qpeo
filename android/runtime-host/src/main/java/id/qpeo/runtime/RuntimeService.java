package id.qpeo.runtime;
import android.app.*;
import android.content.*;
import android.os.*;
import java.lang.Process;
import java.io.*;

public final class RuntimeService extends Service {
    static volatile String state="Stopped", pairing=null;
    private Process process,graphicsProcess;
    private Thread worker;
    private volatile boolean stopping;
    @Override public void onCreate(){
        super.onCreate();
        NotificationManager n=getSystemService(NotificationManager.class);
        n.createNotificationChannel(new NotificationChannel("qpeo-native","Qpeo local runtime",NotificationManager.IMPORTANCE_LOW));
    }
    @Override public int onStartCommand(Intent i,int flags,int id){
        if(i!=null&&"stop".equals(i.getAction())){stopSelf();return START_NOT_STICKY;}
        Intent stop=new Intent(this,RuntimeService.class).setAction("stop");
        PendingIntent pending=PendingIntent.getService(this,1,stop,PendingIntent.FLAG_IMMUTABLE|PendingIntent.FLAG_UPDATE_CURRENT);
        Notification note=new Notification.Builder(this,"qpeo-native").setSmallIcon(android.R.drawable.stat_notify_sync)
            .setContentTitle("Qpeo local Linux").setContentText("Running on this device").setOngoing(true)
            .addAction(new Notification.Action.Builder(null,"Stop",pending).build()).build();
        startForeground(22,note);
        synchronized(this){
            if(worker!=null&&worker.isAlive())return START_NOT_STICKY;
            stopping=false;pairing=null;state="Starting Linux runtime";
            worker=new Thread(()->{
                try{
                    Process p=RunnerLaunch.start(this);
                    synchronized(this){if(stopping){stopProcess(p);return;}process=p;}
                    try(BufferedReader r=new BufferedReader(new InputStreamReader(p.getInputStream()))){
                        String line;
                        while((line=r.readLine())!=null){
                            if(line.equals("Qpeo graphics requested")){startGraphics();continue;}
                            String prefix="Qpeo local companion pairing key: ";
                            if(line.startsWith(prefix)){
                                String k=line.substring(prefix.length()).trim();
                                if(k.matches("[A-Za-z0-9_-]{43}")){pairing=k;state="Ready";}
                            }
                        }
                    }
                    p.waitFor();state="Runtime exited ("+p.exitValue()+")";
                }catch(Exception e){state="Linux startup failed";}finally{pairing=null;stopSelf();}
            },"qpeo-native-host");worker.start();
        }
        return START_NOT_STICKY;
    }
    private synchronized void startGraphics(){
        if(stopping||(graphicsProcess!=null&&graphicsProcess.isAlive()))return;
        try{
            Process p=RunnerLaunch.startGraphics(this);graphicsProcess=p;
            // Drain output so a verbose driver cannot block its server.
            new Thread(()->{try(InputStream in=p.getInputStream()){byte[] buf=new byte[4096];while(in.read(buf)!=-1){}}catch(IOException ignored){}},"qpeo-graphics-drain").start();
        }catch(IOException ignored){} // Guest measures renderer and falls back.
    }
    private synchronized void stopGraphics(){
        if(graphicsProcess!=null){graphicsProcess.destroy();try{if(!graphicsProcess.waitFor(2,java.util.concurrent.TimeUnit.SECONDS))graphicsProcess.destroyForcibly();}
            catch(InterruptedException e){graphicsProcess.destroyForcibly();Thread.currentThread().interrupt();}graphicsProcess=null;}
    }
    static void stopProcess(Process p){
        try(OutputStream pipe=p.getOutputStream()){
            pipe.write("STOP\n".getBytes(java.nio.charset.StandardCharsets.US_ASCII));pipe.flush();
        }catch(IOException ignored){}
        // PRoot does not reliably forward SIGTERM to the guest. Ask the
        // companion to clean up first via its inherited owner pipe.
        try{if(!p.waitFor(12,java.util.concurrent.TimeUnit.SECONDS)){p.destroyForcibly();p.waitFor(4,java.util.concurrent.TimeUnit.SECONDS);}}
        catch(InterruptedException e){p.destroyForcibly();Thread.currentThread().interrupt();}
    }
    @Override public void onDestroy(){
        synchronized(this){stopping=true;pairing=null;if(process!=null){Process p=process;new Thread(()->{stopProcess(p);stopGraphics();},"qpeo-native-stop").start();}process=null;}
        if(worker==null)stopGraphics();
        state="Stopped";super.onDestroy();
    }
    @Override public void onTimeout(int startId,int fgsType){stopSelf();}
    @Override public IBinder onBind(Intent i){return null;}
}
