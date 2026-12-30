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
    """,1).replace("send('ready');","""send('ready');
    setTimeout(()=>{document.getElementById('skip').click()},500);
    setTimeout(()=>{
      if(!document.getElementById('mika').width||document.querySelectorAll('#new button').length!==3)throw Error('Incomplete scene');
      document.querySelector('#new button').click()
    },1400);
    setTimeout(()=>{if(!document.body.classList.contains('sheet'))document.getElementById('recover').click()},2450);""")
    import sys,runpy
    sys.path.insert(0,str(root/'android/app/src/main/python'))
    from qpeo_settings import panel_html
    host=panel_html(runpy.run_path(str(root/'qpeo-universal.py'))['PANEL_HTML'],'en')
    host=host.replace('<script>',"""<script>
    const report=value=>fetch('/report/'+encodeURIComponent(value));
    window.confirm=()=>{throw Error('Browser confirm escaped custom dialog')};
    window.onerror=(msg,url,line)=>report(String(msg).slice(0,90)+' '+line);
    window.addEventListener('message',e=>{
      if(e.origin!=='null')return;
      if(e.data.err)return report(e.data.err);
      const a=e.data.action;
      if(a==='ready')report(a);
      if(a==='new')setTimeout(()=>{
        if(!document.getElementById('name').getBoundingClientRect().width||document.body.classList.contains('inStudio'))throw Error('Project page unavailable');
        const provider=document.getElementById('hubProvider'),picker=document.getElementById('hubProviderPicker');
        if(!provider.hidden||!picker.getBoundingClientRect().width)throw Error('Custom provider picker missing');
        picker.click();
        if(document.getElementById('qpeoDialog').hidden||document.querySelectorAll('.dialogOption').length!==4)throw Error('Provider dialog failed');
        document.querySelector('.dialogOption[aria-pressed=true]').click();
        if(!document.getElementById('qpeoDialog').hidden)throw Error('Provider dialog stuck');
        document.getElementById('studioHome').click();
        if(!document.body.classList.contains('inStudio'))throw Error('Home button failed');
        report(a)
      },100);
      if(a==='settings')setTimeout(()=>{
        if(!document.getElementById('settings').open)throw Error('Settings not open');
        document.getElementById('langPicker').click();
        if(document.getElementById('qpeoDialog').hidden||document.querySelectorAll('.dialogOption').length!==2)throw Error('Language picker failed');
        if(!window.qpeoBack()||!document.getElementById('qpeoDialog').hidden||document.body.classList.contains('inStudio'))throw Error('Dialog Back failed');
        document.getElementById('exit').click();
        if(document.getElementById('qpeoDialog').hidden||!document.querySelector('.dialogActions'))throw Error('Exit dialog missing');
        document.querySelector('.dialogActions button').click();
        if(!window.qpeoBack()||!document.body.classList.contains('inStudio'))throw Error('Back failed');
        report(a)
      },100)
    });
    """,1)
    events=[]
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            self.rfile.read(int(self.headers.get('Content-Length',0)))
            data=b'{"phase":"idle","recent":[{"name":"Moon","path":"/Moon"}],"prefs":{"language":"en","auto":false},"hub":{"provider":"gemini","label":"Gemini","pending":[],"ready":false,"running":false},"device":{"configured":true,"free":5000}}'
            self.send_response(200);self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data)
        def do_GET(self):
            if self.path.startswith('/report/'):
                events.append(self.path[8:]);self.send_response(204);self.end_headers();return
            scene=self.path=='/studio.html'
            body=(html if scene else host).encode()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            if scene:self.send_header('Content-Security-Policy',"default-src 'none'; img-src data:; font-src data:; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'")
            self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    with http.server.ThreadingHTTPServer(('127.0.0.1',0),H) as server,tempfile.TemporaryDirectory() as profile:
        threading.Thread(target=server.serve_forever,daemon=True).start()
        proc=subprocess.Popen([chrome,'--headless','--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--autoplay-policy=no-user-gesture-required','--window-size=420,900','--user-data-dir='+profile,'http://127.0.0.1:'+str(server.server_port)+"/#test"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            until=time.monotonic()+28
            while time.monotonic()<until and proc.poll() is None and 'settings' not in events:time.sleep(.15)
            if not events and proc.poll() is not None:
                print('Studio Chrome unavailable on runner');return
            assert events==['ready','new','settings'],events[:6]
            print('Studio: PASS (sandboxed Chrome, portrait, custom pickers, confirm and back)')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=8)
            server.shutdown()
if __name__=='__main__':check()
