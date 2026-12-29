"""Exercise the bundled mobile scene in a sandboxed Chrome frame when available."""
import http.server, threading, tempfile, subprocess, shutil, time
from pathlib import Path

def check():
    chrome=shutil.which('google-chrome') or shutil.which('google-chrome-stable')
    if not chrome:
        print("Studio browser test skipped: Chrome unavailable")
        return
    root=Path(__file__).resolve().parents[1]
    html=(root/'android/app/src/main/assets/studio.html').read_text()
    # Test-only hooks simulate input and report completion. No native bridge.
    html=html.replace('<script>',"""<script>
    window.onerror=(msg,url,line)=>parent.postMessage({err:String(msg).slice(0,110)+' '+line},'*');
    """,1).replace("send('ready');unlock();","""send('ready');unlock();
    setTimeout(()=>{document.getElementById('skip').click()},500);
    setTimeout(()=>{
      if(!document.getElementById('mika').width||document.querySelectorAll('#new button').length!==3)throw Error('Incomplete scene');
      document.querySelector('#new button').click()
    },1400);""")
    events=[]
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            if self.path.startswith('/report/'):
                events.append(self.path[8:]);self.send_response(204);self.end_headers();return
            scene=self.path=='/studio.html'
            body=(html if scene else """<script>
            onmessage=e=>{
              if(e.origin!=='null')return;
              if(e.data.action==='ready')e.source.postMessage({home:true,names:['Moon'],provider:'Gemini'},'*');
              fetch('/report/'+encodeURIComponent(e.data.err||e.data.action))
            }</script><iframe width="376" height="800" sandbox="allow-scripts" allow="autoplay" src="/studio.html"></iframe>""").encode()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            if scene:self.send_header('Content-Security-Policy',"default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),H) as server,tempfile.TemporaryDirectory() as profile:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        proc=subprocess.Popen([chrome,'--headless','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--autoplay-policy=no-user-gesture-required','--window-size=420,900','--user-data-dir='+profile,'http://127.0.0.1:'+str(server.server_port)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            until=time.monotonic()+20
            while time.monotonic()<until and proc.poll() is None and 'new' not in events:time.sleep(.15)
            if not events and proc.poll() is not None:
                print('Studio Chrome unavailable on runner');return
            assert events==['ready','new'],events[:6]
            print('Studio: PASS (sandboxed Chrome, portrait, menu and launch)')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=8)
            server.shutdown()
if __name__=='__main__':check()
