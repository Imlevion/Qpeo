package id.qpeo.local;
import android.app.ActivityManager;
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
    public static String stats(Context c) throws Exception {
        ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
        c.getSystemService(ActivityManager.class).getMemoryInfo(m);
        StatFs disk=new StatFs(c.getFilesDir().getAbsolutePath());
        return new JSONObject().put("model",Build.MANUFACTURER+" "+Build.MODEL).put("android",Build.VERSION.RELEASE)
          .put("cores",Runtime.getRuntime().availableProcessors()).put("available",m.availMem>>20)
          .put("total",m.totalMem>>20).put("low",m.lowMemory).put("free",disk.getAvailableBytes()>>20)
          .put("configured",c.getSharedPreferences("relay",0).contains("value")).toString();
    }
}
