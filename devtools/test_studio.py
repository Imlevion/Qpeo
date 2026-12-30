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
    # Real panel and studio. Instrument only the sandboxed frame.
    html=html.replace('<script>',"""<script>
    window.onerror=(msg,url,line)=>parent.postMessage({err:String(msg).slice(0,110)+' '+line},'*');
    """,1).replace("send('ready');","""send('ready');
    setTimeout(()=>{if(booting)throw Error('Entry cue missed');$('skip').click()},950);
    setTimeout(()=>{document.querySelector('#new button').click()},1700);
    addEventListener('message',e=>{
      if(e.source===parent&&e.data?.check==='settings')$('recover').click()
    });""").replace("src.start(ctx.currentTime+delay);","src.start(ctx.currentTime+delay);if(onSheet)parent.postMessage({played:name},'*');")
    import sys,runpy
    sys.path.insert(0,str(root/'android/app/src/main/python'))
    from qpeo_settings import panel_html
    host=panel_html(runpy.run_path(str(root/'qpeo-universal.py'))['PANEL_HTML'],'en')
    host=host.replace('<script>',"""<script>
    let played=0;
    const report=value=>fetch('/report/'+encodeURIComponent(value));
    const sleep=ms=>new Promise(r=>setTimeout(r,ms));
    function hit(sel){
      const el=document.querySelector(sel);
      if(!el)throw Error('missing '+sel);
      const b=el.getBoundingClientRect(),x=b.x+b.width/2,y=b.y+b.height/2,top=document.elementFromPoint(x,y);
      if(b.width<30||b.height<25||!top||!el.contains(top)||el.disabled||!el.checkVisibility({opacityProperty:true,visibilityProperty:true}))
        throw Error('not tappable '+sel+' at '+Math.round(x)+','+Math.round(y)+' top '+top?.tagName+' '+top?.id);
      return el
    }
    window.confirm=()=>{throw Error('Browser confirmation')};
    window.onerror=(msg,url,line)=>report(String(msg).slice(0,100)+' '+line);
    window.onunhandledrejection=e=>report(String(e.reason).slice(0,160));
    window.addEventListener('message',async e=>{
      if(e.origin!=='null')return;
      if(e.data.err)return report(e.data.err);
      if(e.data.played){played++;return}
      const a=e.data.action;
      if(a==='ready'){
        if(sessionStorage.getItem('replay')){
          await sleep(500);
          if(!document.body.classList.contains('inStudio'))throw Error('Save left a sheet open');
          await report('replayed');return
        }
        report(a)
      }
      if(a==='new'){
        await sleep(600);
        hit('#name');hit('#gear').click();await sleep(340);
        if(!document.getElementById('projectOptions').open||document.querySelector('main').dataset.screen!=='new')throw Error('Wrong options');
        hit('#gear').click();await sleep(180);
        hit('#hubProviderPicker').click();await sleep(400);
        if(document.querySelectorAll('.dialogOption').length!==4)throw Error('Provider count');
        const from=hit('.dialogOption'),to=hit('.dialogOption:nth-child(2)');
        const point=(type,target)=>{
          const box=target.getBoundingClientRect();
          from.dispatchEvent(new PointerEvent(type,{pointerId:7,pointerType:'touch',isPrimary:true,bubbles:true,clientX:box.x+box.width/2,clientY:box.y+box.height/2}))
        };
        point('pointerdown',from);
        if(!from.classList.contains('tracking'))throw Error('No preview on contact');
        point('pointermove',to);
        if(from.classList.contains('tracking')||!to.classList.contains('tracking'))throw Error('No slide preview');
        point('pointerup',to);
        from.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,detail:1}));
        if(document.querySelector('.tracking')||document.getElementById('qpeoDialog').hidden)throw Error('Slide committed');
        hit('.dialogOption:nth-child(2)').click();await sleep(250);
        if(!document.getElementById('qpeoDialog').hidden)throw Error('Select stuck');
        hit('#studioHome').click();await sleep(500);
        if(!document.body.classList.contains('inStudio'))throw Error('Home failed');
        await report(a);
        document.getElementById('studio').contentWindow.postMessage({check:'settings'},'*')
      }
      if(a==='settings'){
        await sleep(650);
        hit('#langPicker').click();await sleep(400);
        hit('.dialogOption:nth-child(2)').click();
        if(document.getElementById('lang').value!=='id')throw Error('Language selection failed');
        hit('#langPicker').click();await sleep(360);
        if(!window.qpeoBack()||!document.getElementById('qpeoDialog').hidden||document.body.classList.contains('inStudio'))throw Error('Dialog back failed');
        const check=document.getElementById('safe');check.scrollIntoView({block:'center'});await sleep(140);
        hit('#safe').click();if(!check.checked)throw Error('Toggle failed');
        document.getElementById('exit').scrollIntoView({block:'center'});await sleep(160);
        hit('#exit').click();await sleep(400);hit('.dialogPrimary');hit('.dialogActions button:first-child').click();
        document.getElementById('langPicker').scrollIntoView({block:'center'});await sleep(180);
        hit('#langPicker').click();await sleep(375);hit('.dialogOption').click();
        if(document.getElementById('lang').value!=='en')throw Error('Same language test failed');
        if(!played)throw Error('No panel audio played');
        await report(a);
        sessionStorage.setItem('replay','1');
        document.getElementById('savePrefs').scrollIntoView({block:'center'});await sleep(180);
        hit('#savePrefs').click()
      }
    });
    """,1)
    events=[]
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            import json
            request=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))))
            if request['action']=='hub_select':events.append(request['provider'])
            if request['action']=='settings':events.append('saved' if request.get('language')=='en' else 'wrong-language')
            if request['action']=='exit':events.append('unexpected-exit')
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
            while time.monotonic()<until and proc.poll() is None and 'replayed' not in events and all(x in ('ready','chatgpt','new','settings','saved') for x in events):time.sleep(.15)
            if not events and proc.poll() is not None:raise AssertionError('Studio Chrome quit before launch')
            assert events==['ready','chatgpt','new','settings','saved','replayed'],events[:8]
            print('Studio: PASS (sandboxed Chrome, portrait, visible hit targets, touch slide, project options, provider, language, SFX, confirm cancel, back, save replay)')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=8)
            server.shutdown()
if __name__=='__main__':check()
