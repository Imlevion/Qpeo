package id.qpeo.local;

import java.net.URL;
import java.net.HttpURLConnection;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.Map;
import java.util.List;
import org.json.JSONObject;

/** A bounded HTTPS round trip through Android's platform TLS trust store. */
public final class PublicProbe {
    private PublicProbe() {}
    public static String request(String address, String method, String token, String body) throws Exception {
        URL url = new URL(address);
        if (!"https".equals(url.getProtocol()) || !url.getHost().matches("[a-z0-9-]+\\.trycloudflare\\.com")
                || url.getPort()!=-1 || url.getUserInfo()!=null || url.getRef()!=null || url.getQuery()!=null
                || !("GET".equals(method)||"POST".equals(method))) throw new IllegalArgumentException("Invalid MCP probe");
        HttpURLConnection c = (HttpURLConnection)url.openConnection();
        try {
            c.setConnectTimeout(5000);
            c.setReadTimeout(5000);
            c.setInstanceFollowRedirects(false);
            c.setRequestMethod(method);
            c.setRequestProperty("Accept","application/json, text/event-stream");
            c.setRequestProperty("Cache-Control","no-store");
            if (token!=null&&!token.isEmpty()) c.setRequestProperty("Authorization","Bearer "+token);
            if (body!=null&&!body.isEmpty()) {
                byte[] data=body.getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type","application/json");
                c.setFixedLengthStreamingMode(data.length);
                try(java.io.OutputStream out=c.getOutputStream()){out.write(data);}
            }
            int status=c.getResponseCode();
            JSONObject headers=new JSONObject();
            for(Map.Entry<String,List<String>> entry:c.getHeaderFields().entrySet()){
                if(entry.getKey()!=null && entry.getValue()!=null && !entry.getValue().isEmpty())
                    headers.put(entry.getKey(),entry.getValue().get(0));
            }
            InputStream stream=status>=400?c.getErrorStream():c.getInputStream();
            ByteArrayOutputStream result=new ByteArrayOutputStream();
            if(stream!=null)try(InputStream in=stream){
                byte[] buf=new byte[4096]; int n;
                while((n=in.read(buf))!=-1){
                    if(result.size()+n>65536)throw new java.io.IOException("MCP probe response exceeds limit");
                    result.write(buf,0,n);
                }
            }
            return new JSONObject().put("status",status).put("headers",headers)
                    .put("body",new String(result.toByteArray(),StandardCharsets.UTF_8)).toString();
        } finally {c.disconnect();}
    }
}
