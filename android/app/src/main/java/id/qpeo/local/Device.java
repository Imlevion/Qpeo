package id.qpeo.local;
import android.content.Context;
import android.os.*;
import android.security.keystore.*;
import android.util.Base64;
import java.security.KeyStore;
import javax.crypto.*;
import javax.crypto.spec.GCMParameterSpec;
import org.json.JSONObject;

public final class Device {
    private static final String ALIAS="qpeo.ngrok.v1";
    private static SecretKey key() throws Exception {
        KeyStore store=KeyStore.getInstance("AndroidKeyStore");
        store.load(null);
        if(store.containsAlias(ALIAS))return (SecretKey)store.getKey(ALIAS,null);
        KeyGenerator g=KeyGenerator.getInstance("AES","AndroidKeyStore");
        g.init(new KeyGenParameterSpec.Builder(ALIAS,KeyProperties.PURPOSE_ENCRYPT|KeyProperties.PURPOSE_DECRYPT)
            .setBlockModes(KeyProperties.BLOCK_MODE_GCM).setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE).build());
        return g.generateKey();
    }
    public static synchronized void save(Context c,String token) throws Exception {
        savePrivate(c,"relay",token);
        if(!c.getSharedPreferences("oauth",0).edit().clear().commit())throw new java.io.IOException();
    }
    public static synchronized void saveRuntime(Context c,String value) throws Exception { savePrivate(c,"runtime",value); }
    public static synchronized String readRuntime(Context c) throws Exception { return readPrivate(c,"runtime"); }
    public static synchronized void saveNative(Context c,String value) throws Exception { savePrivate(c,"native",value); }
    public static synchronized String readNative(Context c) throws Exception { return readPrivate(c,"native"); }
    public static synchronized void saveOAuth(Context c,String token) throws Exception { savePrivate(c,"oauth",token); }
    private static void savePrivate(Context c,String name,String token) throws Exception {
        android.content.SharedPreferences.Editor e=c.getSharedPreferences(name,0).edit().clear();
        if(!token.isEmpty()){
            Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
            cipher.init(Cipher.ENCRYPT_MODE,key());
            e.putString("iv",Base64.encodeToString(cipher.getIV(),2))
             .putString("value",Base64.encodeToString(cipher.doFinal(token.getBytes("UTF-8")),2));
        }
        if(!e.commit())throw new java.io.IOException();
    }
    public static synchronized String read(Context c) throws Exception {
        return readPrivate(c,"relay");
    }
    public static synchronized String readOAuth(Context c) throws Exception { return readPrivate(c,"oauth"); }
    private static String readPrivate(Context c,String name) throws Exception {
        android.content.SharedPreferences p=c.getSharedPreferences(name,0);
        if(!p.contains("value"))return "";
        Cipher cipher=Cipher.getInstance("AES/GCM/NoPadding");
        cipher.init(Cipher.DECRYPT_MODE,key(),new GCMParameterSpec(128,Base64.decode(p.getString("iv",""),2)));
        return new String(cipher.doFinal(Base64.decode(p.getString("value",""),2)),"UTF-8");
    }
    public static void workflowNotice(Context c,String kind) {
        android.app.NotificationManager nm=c.getSystemService(android.app.NotificationManager.class);
        if(kind.isEmpty()){nm.cancel(21);nm.cancel(22);return;}
        if(kind.equals("visual_open")||kind.equals("render_open")){
            if(Build.VERSION.SDK_INT>=33 && c.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED)return;
            nm.createNotificationChannel(new android.app.NotificationChannel("visual","Project previews",android.app.NotificationManager.IMPORTANCE_LOW));
            android.app.PendingIntent view=android.app.PendingIntent.getActivity(c,22,
                new android.content.Intent(c,PreviewActivity.class).putExtra("render",kind.equals("render_open"))
                    .addFlags(android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP),
                android.app.PendingIntent.FLAG_IMMUTABLE|android.app.PendingIntent.FLAG_UPDATE_CURRENT);
            nm.notify(22,new android.app.Notification.Builder(c,"visual").setSmallIcon(R.drawable.ic_qpeo_status)
                .setContentTitle("Qpeo · Preview").setContentText("Tap to open the current visual session")
                .setOnlyAlertOnce(true).setTimeoutAfter(900000).setContentIntent(view).setAutoCancel(true).build());
            return;
        }
        String message;
        switch(kind){
            case "preview":message="AI needs visual feedback. Open Qpeo to share a project preview.";break;
            case "local_runtime":message="AI needs local runtime permission. Review the request in Qpeo.";break;
            case "native_runtime":message="AI needs trusted Linux permission. Review the request in Qpeo.";break;
            case "cloud_runtime":message="AI requested the configured cloud runtime. Review in Qpeo.";break;
            default:return;
        }
        nm.createNotificationChannel(new android.app.NotificationChannel("workflow","Qpeo requests",android.app.NotificationManager.IMPORTANCE_HIGH));
        android.app.PendingIntent open=android.app.PendingIntent.getActivity(c,21,
            new android.content.Intent(c,MainActivity.class).addFlags(android.content.Intent.FLAG_ACTIVITY_CLEAR_TOP|android.content.Intent.FLAG_ACTIVITY_SINGLE_TOP),
            android.app.PendingIntent.FLAG_IMMUTABLE|android.app.PendingIntent.FLAG_UPDATE_CURRENT);
        if(Build.VERSION.SDK_INT>=33 && c.checkSelfPermission(android.Manifest.permission.POST_NOTIFICATIONS)!=android.content.pm.PackageManager.PERMISSION_GRANTED)return;
        nm.notify(21,new android.app.Notification.Builder(c,"workflow").setSmallIcon(R.drawable.ic_qpeo_status)
            .setContentTitle("Qpeo • AI needs you").setContentText(message)
            .setStyle(new android.app.Notification.BigTextStyle().bigText(message)).setContentIntent(open).setAutoCancel(true).build());
    }
    public static String stats(Context c) throws Exception {
        return DevicePressure.read(c)
          .put("configured",c.getSharedPreferences("relay",0).contains("value")).toString();
    }
}
