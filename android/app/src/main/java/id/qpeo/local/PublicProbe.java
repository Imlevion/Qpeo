package id.qpeo.local;

import java.net.InetAddress;
import java.net.UnknownHostException;
import java.io.InputStream;
import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.concurrent.TimeUnit;
import org.json.JSONObject;
import okhttp3.Dns;
import okhttp3.HttpUrl;
import okhttp3.MediaType;
import okhttp3.OkHttpClient;
import okhttp3.Request;
import okhttp3.RequestBody;
import okhttp3.Response;
import okhttp3.dnsoverhttps.DnsOverHttps;

/** HTTPS MCP probe with normal platform DNS and scoped public DoH recovery.
 * Never changes device DNS settings, bypasses TLS, or resolves arbitrary names. */
public final class PublicProbe {
    private PublicProbe() {}
    private static final String HOST="[a-z0-9]+(?:-[a-z0-9]+){2,}\\.trycloudflare\\.com";
    private static final OkHttpClient BASE = new OkHttpClient.Builder()
        .connectTimeout(5,TimeUnit.SECONDS).readTimeout(6,TimeUnit.SECONDS)
        .callTimeout(12,TimeUnit.SECONDS).followRedirects(false).followSslRedirects(false).build();
    private static final DnsOverHttps CLOUDFLARE = resolver("https://cloudflare-dns.com/dns-query",
        new byte[]{1,1,1,1},new byte[]{1,0,0,1});
    private static final DnsOverHttps GOOGLE = resolver("https://dns.google/dns-query",
        new byte[]{8,8,8,8},new byte[]{8,8,4,4});
    private static DnsOverHttps resolver(String url, byte[] first, byte[] second) {
        try {
            return new DnsOverHttps.Builder().client(BASE).url(HttpUrl.get(url))
                .bootstrapDnsHosts(InetAddress.getByAddress(first),InetAddress.getByAddress(second))
                .includeIPv6(true).build();
        } catch (UnknownHostException e) { throw new IllegalStateException(e); }
    }
    private static List<InetAddress> publicDns(String host) throws UnknownHostException {
        if(!host.matches(HOST))throw new UnknownHostException("Not a Qpeo tunnel");
        try {return CLOUDFLARE.lookup(host);}
        catch(UnknownHostException first) {
            try {return GOOGLE.lookup(host);}
            catch(UnknownHostException second){
                UnknownHostException e=new UnknownHostException("DNS publik belum menemukan domain tunnel");
                e.initCause(second);throw e;
            }
        }
    }
    private static final Dns SCOPED_DNS = hostname -> {
        if(!hostname.matches(HOST))return Dns.SYSTEM.lookup(hostname);
        try {return Dns.SYSTEM.lookup(hostname);}
        catch(UnknownHostException e){return publicDns(hostname);}
    };
    private static final OkHttpClient CLIENT=BASE.newBuilder().dns(SCOPED_DNS)
        .callTimeout(20,TimeUnit.SECONDS).build();
    public static String request(String address, String method, String token, String body) throws Exception {
        HttpUrl url=HttpUrl.get(address);
        if(!"https".equals(url.scheme()) || !url.host().matches(HOST) && !url.host().matches("[a-z0-9-]+[.]ngrok(-free)?[.](dev|app|io)")
                || url.port()!=443 || !url.username().isEmpty() || !url.password().isEmpty()
                || url.fragment()!=null || url.query()!=null
                || !("GET".equals(method)||"POST".equals(method)))throw new IllegalArgumentException("Invalid MCP probe");
        Request.Builder builder=new Request.Builder().url(url).header("Accept","application/json, text/event-stream")
                .header("Cache-Control","no-store");
        if(token!=null&&!token.isEmpty())builder.header("Authorization","Bearer "+token);
        if("POST".equals(method))builder.post(RequestBody.create(body,MediaType.get("application/json")));
        else builder.get();
        try(Response r=CLIENT.newCall(builder.build()).execute()){
            JSONObject headers=new JSONObject();
            for(String name:r.headers().names())headers.put(name,r.header(name));
            ByteArrayOutputStream result=new ByteArrayOutputStream();
            if(r.body()!=null)try(InputStream in=r.body().byteStream()){
                byte[] buf=new byte[4096];int n;
                while((n=in.read(buf))!=-1){
                    if(result.size()+n>65536)throw new java.io.IOException("MCP probe response exceeds limit");
                    result.write(buf,0,n);
                }
            }
            return new JSONObject().put("status",r.code()).put("headers",headers)
                .put("body",new String(result.toByteArray(),StandardCharsets.UTF_8)).toString();
        }
    }
}
