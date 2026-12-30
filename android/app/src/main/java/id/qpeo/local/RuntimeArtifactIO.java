package id.qpeo.local;

import android.content.Context;
import android.webkit.WebView;
import android.util.Base64;
import org.json.*;
import java.io.*;
import java.security.MessageDigest;
import java.util.*;
import java.util.function.BooleanSupplier;

/** Bounded chunk transport from a runtime-owned WebView; no native JS interface. */
final class RuntimeArtifactIO {
    static final int CHUNK=49152, LIMIT=8*1024*1024, TOTAL=16*1024*1024;
    interface Complete {void done(File dir,JSONArray manifest,String error);}
    static void remove(File dir){if(dir==null)return;File[] a=dir.listFiles();if(a!=null)for(File f:a)f.delete();dir.delete();}
    static String hash(File f)throws Exception{
        MessageDigest md=MessageDigest.getInstance("SHA-256");try(InputStream in=new FileInputStream(f)){byte[] b=new byte[65536];int n;while((n=in.read(b))!=-1)md.update(b,0,n);}
        StringBuilder s=new StringBuilder();for(byte b:md.digest())s.append(String.format(Locale.ROOT,"%02x",b&255));return s.toString();
    }
    static void collect(Context c,WebView web,JSONArray manifest,JSONArray expected,String function,BooleanSupplier active,Complete callback){
        try{
            if(manifest==null||expected==null||manifest.length()!=expected.length()||manifest.length()>8)throw new IOException("Unexpected artifact manifest");
            HashSet<String> names=new HashSet<>();for(int i=0;i<expected.length();i++)names.add(expected.getString(i));
            long total=0;for(int i=0;i<manifest.length();i++){
                JSONObject m=manifest.getJSONObject(i);int bytes=m.getInt("bytes");
                if(!names.remove(m.getString("name"))||bytes<1||bytes>LIMIT)throw new IOException("Invalid artifact size or name");
                total+=bytes;if(total>TOTAL)throw new IOException("Artifact budget exceeded");
            }
            if(manifest.length()==0){callback.done(null,new JSONArray(),null);return;}
            File dir=File.createTempFile("qpeo-runtime-output-","",c.getCacheDir());
            if(!dir.delete()||!dir.mkdir())throw new IOException("Output cache unavailable");
            Transfer transfer=new Transfer(web,manifest,function,active,callback,dir);
            new android.os.Handler(android.os.Looper.getMainLooper()).postDelayed(()->transfer.fail("Artifact transfer timed out"),60000);
            transfer.next();
        }catch(Exception e){callback.done(null,null,"Invalid or oversized runtime outputs");}
    }
    private static final class Transfer {
        final WebView web;final JSONArray manifest;final String function;final BooleanSupplier active;final Complete callback;final File dir;final JSONArray verified=new JSONArray();
        int index=0,offset=0;boolean done=false;
        Transfer(WebView web,JSONArray manifest,String function,BooleanSupplier active,Complete callback,File dir){this.web=web;this.manifest=manifest;this.function=function;this.active=active;this.callback=callback;this.dir=dir;}
        void fail(String why){if(done)return;done=true;remove(dir);callback.done(null,null,why);}
        void next(){
            if(done)return;if(!active.getAsBoolean()){fail("Artifact transfer cancelled");return;}
            if(index==manifest.length()){done=true;callback.done(dir,verified,null);return;}
            try{
                JSONObject m=manifest.getJSONObject(index);int size=m.getInt("bytes"),length=Math.min(CHUNK,size-offset);
                web.evaluateJavascript("window."+function+"("+index+","+offset+","+length+")",raw->{
                    if(!active.getAsBoolean()){fail("Artifact transfer cancelled");return;}
                    try{
                        Object value=new JSONTokener(raw).nextValue();if(!(value instanceof String))throw new IOException("Missing output bytes");
                        String encoded=(String)value;if(encoded.length()>CHUNK*2)throw new IOException("Output chunk too large");
                        byte[] chunk=Base64.decode(encoded,Base64.DEFAULT);if(chunk.length!=length)throw new IOException("Incorrect output chunk length");
                        File file=new File(dir,"part-"+index);
                        try(OutputStream out=new FileOutputStream(file,offset>0)){out.write(chunk);}
                        offset+=chunk.length;
                        if(offset==size){
                            verified.put(new JSONObject().put("name",m.getString("name")).put("bytes",size).put("sha256",hash(file)).put("local_path",file.getCanonicalPath()));
                            index++;offset=0;
                        }
                        next();
                    }catch(Exception e){fail("Artifact chunk verification failed");}
                });
            }catch(Exception e){fail("Could not transfer artifact");}
        }
    }
}
