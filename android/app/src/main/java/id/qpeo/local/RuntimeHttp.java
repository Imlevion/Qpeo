package id.qpeo.local;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.TimeUnit;
import okhttp3.HttpUrl;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import org.json.JSONObject;

/** Dedicated transport for a user-configured Modal execution endpoint; never follows redirects. */
public final class RuntimeHttp {
    private static final OkHttpClient CLIENT=new OkHttpClient.Builder()
        .connectTimeout(10,TimeUnit.SECONDS).readTimeout(85,TimeUnit.SECONDS)
        .writeTimeout(30,TimeUnit.SECONDS).callTimeout(95,TimeUnit.SECONDS)
        .followRedirects(false).followSslRedirects(false).build();

    public static String request(String address,String key,String body) throws Exception {
        HttpUrl url=HttpUrl.get(address);
        if(!"https".equals(url.scheme())||!url.host().matches("[a-z0-9][a-z0-9-]{1,180}\\.modal\\.run")||
            url.port()!=443||!url.username().isEmpty()||!url.password().isEmpty()||
            !"/".equals(url.encodedPath())||url.query()!=null||url.fragment()!=null||
            !key.matches("[A-Za-z0-9._~-]{40,512}")||body.getBytes(StandardCharsets.UTF_8).length>6*1024*1024)
            throw new IllegalArgumentException("Invalid external runtime configuration");
        Request req=new Request.Builder().url(url).header("Authorization","Bearer "+key)
            .header("Cache-Control","no-store").header("Accept","application/json")
            .post(RequestBody.create(body,MediaType.get("application/json"))).build();
        try(Response res=CLIENT.newCall(req).execute()){
            ByteArrayOutputStream out=new ByteArrayOutputStream();
            if(res.body()!=null)try(InputStream in=res.body().byteStream()){
                byte[] bytes=new byte[4096];int n;
                while((n=in.read(bytes))!=-1){
                    if(out.size()+n>62000)throw new java.io.IOException("Runtime response exceeds budget");
                    out.write(bytes,0,n);
                }
            }
            if(res.code()==401||res.code()==403)return new JSONObject().put("error","runtime_authorization_failed").toString();
            if(res.code()>=300&&res.code()<400)return new JSONObject().put("error","runtime_redirect_rejected").toString();
            try{return new JSONObject(new String(out.toByteArray(),StandardCharsets.UTF_8)).toString();}
            catch(Exception e){return new JSONObject().put("error","runtime_http_"+res.code()).toString();}
        }
    }
}
