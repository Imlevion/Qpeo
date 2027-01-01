// Private stdin carries the per-installation credential. No web dashboard or shell.
package main
import (
 "bufio"
 "context"
 "fmt"
 "os"
 "net/http"
 "net/http/httputil"
 "net/url"
 "strconv"
 "time"
 "regexp"
 "golang.ngrok.com/ngrok/v2"
)
func main(){
 if len(os.Args)!=2 {return}
 port,err:=strconv.Atoi(os.Args[1]); if err!=nil||port<1024||port>65535{return}
 scanner:=bufio.NewScanner(os.Stdin)
 if !scanner.Scan()||scanner.Text()==""{return}
 agent,err:=ngrok.NewAgent(ngrok.WithAuthtoken(scanner.Text()))
 if err!=nil{return}
 listener,err:=agent.Listen(context.Background())
 if err!=nil{
  fmt.Println(regexp.MustCompile("ERR_NGROK_[0-9]+").FindString(err.Error()))
  return
 }
 defer listener.Close()
 public:=listener.URL()
 if public.Scheme!="https"{return}
 target,_:=url.Parse("http://127.0.0.1:"+strconv.Itoa(port))
 proxy:=httputil.NewSingleHostReverseProxy(target)
 server:=http.Server{ReadHeaderTimeout:5*time.Second,ReadTimeout:15*time.Second,WriteTimeout:65*time.Second,IdleTimeout:75*time.Second,MaxHeaderBytes:32768,Handler:http.HandlerFunc(func(w http.ResponseWriter,r *http.Request){
  if r.Host!=public.Host||r.Header.Get("Upgrade")!=""{http.Error(w,"Invalid request",403);return}
  proxy.ServeHTTP(w,r)
 })}
 fmt.Println(public.Hostname())
 server.Serve(listener)
}
