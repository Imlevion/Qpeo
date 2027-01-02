"""Exercise the bundled mobile scene in a sandboxed Chrome frame when available."""
import http.server, threading, tempfile, subprocess, shutil, time, os
from pathlib import Path

def check(size=None):
    if size is None:
        for viewport in ("320,640","360,720","420,900","800,1200","1200,800"):check(viewport)
        return
    chrome=shutil.which('google-chrome') or shutil.which('google-chrome-stable') or shutil.which('chromium')
    if not chrome:
        if os.getenv("QPEO_REQUIRE_BROWSER"):raise RuntimeError("Chrome required for the browser acceptance gate")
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
      if(e.source!==parent)return;
      if(e.data?.check==='busy'){
        if(!document.body.classList.contains('busyProject')||!$('currentInfo').textContent.includes('Moon')||all('#new button')[1].disabled||all('#recent button').some(b=>b.disabled)||$('recover').getBoundingClientRect().width===0||$('recent').getBoundingClientRect().width===0)throw Error('Confusing current project state');
        parent.postMessage({busyOk:true},'*')
      }
      if(e.data?.check==='unlocked'){
        if(document.body.classList.contains('busyProject')||!$('currentInfo').hidden||all('#new button')[1].disabled||all('#recent button').some(b=>b.disabled))throw Error('Project controls stayed locked after review');
        parent.postMessage({unlockedOk:true},'*')
      }
      function tapScene(b){
        b.scrollIntoView({block:'nearest',inline:'nearest'});
        const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
        const hit=document.elementFromPoint(x,y);
        if(b.disabled||b.closest('[inert]')||!b.contains(hit)||!b.checkVisibility({opacityProperty:true,visibilityProperty:true}))throw Error('Home action not tappable: '+b.textContent);
        for(const type of ['pointerdown','pointerup'])hit.dispatchEvent(new PointerEvent(type,{pointerId:44,pointerType:'touch',isPrimary:true,bubbles:true,clientX:x,clientY:y,button:0}));
        hit.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,detail:1,clientX:x,clientY:y}));
      }
      if(e.data?.check==='resumePrepared')tapScene(all('#new button')[0]);
      if(e.data?.check==='switchFolder'||e.data?.check==='activeFolder')tapScene(all('#new button')[1]);
      if(e.data?.check==='directSound'){
        const list=$('list'),settings=$('recover').getBoundingClientRect(),edge=list.getBoundingClientRect();
        if(list.scrollHeight>list.clientHeight+1||settings.bottom>edge.bottom-1||settings.top<edge.top)throw Error('Settings clipped or outer scroll '+JSON.stringify([list.scrollHeight,list.clientHeight,settings.bottom,edge.bottom]));
        const a=$('repeat').getBoundingClientRect(), b0=$('sound').getBoundingClientRect();
        if(Math.abs(a.width-b0.width)>1||Math.abs(a.height-b0.height)>1||Math.abs(a.top-b0.top)>1||b0.left-a.right<10||a.width<44||b0.width<44)throw Error('Quick controls not aligned/spaced: '+JSON.stringify([a.toJSON(),b0.toJSON()]));
        if(!$('repeat').contains(document.elementFromPoint(a.x+a.width/2,a.y+a.height/2)))throw Error('Replay icon not tappable');

        const b=$('sound'),r=b.getBoundingClientRect();
        const target=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
        if(b.inert||!b.contains(target)||!b.checkVisibility({opacityProperty:true,visibilityProperty:true}))throw Error('Sound icon not tappable after returning');
        const before=muted;
        target.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,detail:1}));
        if(muted===before)throw Error('Direct sound click did not toggle');
        parent.postMessage({directSoundOk:true,muted},'*')
      }
      if(e.data?.check==='holdRecent'){
        const b=$('recentRows').querySelector('button');b.scrollIntoView({block:'nearest'});
        const r=b.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
        if(!b.contains(document.elementFromPoint(x,y)))throw Error('Recent row not tappable');
        const event=type=>b.dispatchEvent(new PointerEvent(type,{pointerId:21,pointerType:'touch',isPrimary:true,bubbles:true,clientX:x,clientY:y,button:0}));
        event('pointerdown');setTimeout(()=>{event('pointerup');b.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,detail:1}));if(phase!=='menu')throw Error('Hold also opened recent');parent.postMessage({holdOk:true},'*')},690)
      }
      if(e.data?.check==='folder')document.querySelector('#new [data-preset="2"]').click();
      if(e.data?.check==='setup')document.querySelector('#new [data-preset="3"]').click();
      if(e.data?.check==='settings')$('recover').click()
      if(e.data?.check==='muted'){
        if(!muted||voices.size||$('sound').getAttribute('aria-pressed')!=='true')throw Error('Sound did not mute');
        studioSound('save');if(voices.size)throw Error('Muted sound resumed');
        parent.postMessage({mutedOk:true},'*')
      }
      if(e.data?.check==='toggleLocked'){
        locked=true;$('sound').click();
        if(!muted)throw Error('Locked audio toggle did not mute');
        parent.postMessage({lockedMuteOk:true},'*')
      }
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
      let b=el.getBoundingClientRect();
      const panel=el.closest('main'),bounds=panel?.getBoundingClientRect(),header=panel?.querySelector('header')?.getBoundingClientRect();
      // The mobile sheet covers only part of the window. A rect may be
      // technically inside the browser viewport but clipped by the sheet.
      if(b.width>0&&(b.y<90||b.bottom>innerHeight-12||(bounds&&(b.y<(header?.bottom??bounds.y)+8||b.bottom>bounds.bottom-12))))el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'});
      b=el.getBoundingClientRect();
      const x=b.x+b.width/2,y=b.y+b.height/2,top=document.elementFromPoint(x,y);
      if(b.width<30||b.height<25||!top||!el.contains(top)||el.disabled||!el.checkVisibility({opacityProperty:true,visibilityProperty:true}))
        throw Error('not tappable '+sel+' at '+Math.round(x)+','+Math.round(y)+' top '+top?.tagName+' '+top?.id);
      return el
    }
    function auditStack(scope=document.querySelector('main')){
      // Inspect all visible interactive leaves, including dynamically inserted
      // controls across wrapper/section boundaries and both axes.
      const controls=[...scope.querySelectorAll('button,a.action,summary,label.check,input:not([type=hidden]),textarea,select')].filter(el=>
        !el.closest('header,#recent')&&!el.closest('[hidden]')&&!el.matches('label.check input')&&
        el.checkVisibility({visibilityProperty:true})&&el.getBoundingClientRect().width>0&&el.getBoundingClientRect().height>0);
      const label=el=>el.id||el.textContent.trim().slice(0,32)||el.tagName;
      for(let i=0;i<controls.length;i++)for(let j=i+1;j<controls.length;j++){
        const el=controls[i],other=controls[j];
        if(el.contains(other)||other.contains(el))continue;
        const a=el.getBoundingClientRect(),b=other.getBoundingClientRect();
        const ox=Math.min(a.right,b.right)-Math.max(a.left,b.left),oy=Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top);
        const listRows=el.parentElement===other.parentElement&&el.parentElement.matches('#pickerItems,#changes,#recent');
        if(ox>3&&oy>3)throw Error('Overlapping controls '+label(el)+' / '+label(other));
        if(!listRows&&((ox>20&&oy<=1&&oy>-8)||(oy>20&&ox<=1&&ox>-8)))
          throw Error('Crowded controls '+label(el)+' / '+label(other)+' : '+Math.round(Math.min(ox,oy)));
      }
    }
    function checkRoute(sel,route){
      let observed=null;const listener=e=>observed=e.detail;
      window.addEventListener('qpeo:native-route',listener);hit(sel).click();
      window.removeEventListener('qpeo:native-route',listener);
      if(observed!==route)throw Error('Wrong native route for '+sel+': '+observed);
    }
    window.confirm=()=>{throw Error('Browser confirmation')};
    window.onerror=(msg,url,line)=>report(String(msg).slice(0,100)+' '+line);
    window.onunhandledrejection=e=>report(String(e.reason).slice(0,160));
    window.addEventListener('message',async e=>{
      if(e.origin!=='null')return;
      if(e.data.err)return report(e.data.err);
      if(e.data.played){played++;return}
      if(e.data.mutedOk){window.mutedVerified=true;return}
      if(e.data.lockedMuteOk){window.lockedMuteVerified=true;return}
      if(e.data.directSoundOk){window.directSoundVerified=e.data.muted;return}
      if(e.data.holdOk){window.holdVerified=true;return}
      if(e.data.busyOk){window.busyVerified=true;return}
      if(e.data.unlockedOk){window.unlockVerified=true;return}
      const a=e.data.action;
      if(a==='folder'&&window.testingSwitch)return;
      if(a==='ready'){
        if(sessionStorage.getItem('replay')){
          await sleep(500);
          if(!document.body.classList.contains('inStudio'))throw Error('Save left a sheet open');
          if(document.getElementById('studioSound').checked)throw Error('Mute not persisted across reload');
          await report('replayed');return
        }
        report(a)
      }
      function exclude(...selectors){
        for(const sel of selectors){
          const el=document.querySelector(sel);
          if(el&&el.checkVisibility({visibilityProperty:true})&&el.getBoundingClientRect().width)throw Error('Repeated control '+sel);
        }
      }
      async function next(screen){
        hit('#studioHome').click();await sleep(500);
        if(!document.body.classList.contains('inStudio'))throw Error('Home failed');
        await report(a);
        document.getElementById('studio').contentWindow.postMessage({check:screen},'*')
      }
      if(a==='new'){
        await sleep(600);
        hit('#name');hit('#pickParent');hit('#prepare');
        const currentBeforeRecovery=current;
        render({...current,folder_recoveries:[{path:'/private/phone',label:'Phone project'}]});
        await sleep(200);hit('#folderRecoveryIdle button');
        message('Safe diagnostic test');hit('#copyDiagnostics');auditStack();message('');
        render(currentBeforeRecovery);await sleep(250);
        const original=current;
        const fake={...original,phase:'prepared',files:['index.html'],folder:'/Projects/Moon',workspace:{name:'Moon',id:'12345678',file_count:1,readonly:false}};
        render(fake);await sleep(350);
        hit('#projectTask');hit('#start');auditStack();
        if(!hit('#trustWorkspace').textContent.includes('OFF'))throw Error('Missing default manual mode');
        render({...fake,workspace:{...fake.workspace,duplicate:true,trusted:true}});
        if(!$('trustWorkspace').textContent.includes('ON')||!$('workspaceScope').textContent.includes('12345678'))throw Error('Missing workspace trust or identity');
        render({...fake,workspace:{...fake.workspace,readonly:true}});
        if(!$('trustWorkspace').hidden)throw Error('Trust available in read-only mode');
        render({...fake,runtime:{local_available:true,native_configured:true}});await sleep(240);
        const localControl=hit('#runtimePreparedButton');
        if(document.getElementById('runtimePreparedButtonNative')||localControl.parentElement.querySelectorAll('button:not([hidden])').length!==1)throw Error('Duplicate local control');
        localControl.click();await sleep(340);auditStack($('qpeoDialog'));
        if(!$('dialogContent').textContent.includes('including Linux'))throw Error('Missing combined choice');
        hit('#dialogContent .dialogCancel').click();await sleep(220);
        let after=document.getElementById('start').parentElement.nextElementSibling;while(after&&!after.getBoundingClientRect().height)after=after.nextElementSibling;
        const gap=after.getBoundingClientRect().top-document.getElementById('start').parentElement.getBoundingClientRect().bottom;
        if(gap<12)throw Error('Prepared controls touch: '+gap);
        hit('#quickSound').click();await sleep(220);
        if(document.getElementById('studioSound').checked)throw Error('Header sound did not mute');
        hit('#quickSound').click();await sleep(200);
        studio();await sleep(280);
        document.getElementById('studio').contentWindow.postMessage({check:'busy'},'*');
        await sleep(350);
        if(!window.busyVerified)throw Error('Current project not verified');
        clearInterval(pollTimer);pollTimer=null;
        const scene=document.getElementById('studio').contentWindow;
        scene.postMessage({check:'resumePrepared'},'*');await sleep(450);
        if(inMenu||sectionName!=='session'||current.phase!=='prepared')throw Error('Prepared resume did not open current project');
        hit('#start');hit('#projectTask').value='Keep draft task text';
        hit('#studioHome').click();await sleep(450);
        window.testingSwitch=true;
        scene.postMessage({check:'switchFolder'},'*');await sleep(850);
        if(inMenu||current.phase!=='idle'||pickerMode!=='existing'||!pickerData)throw Error('Prepared switch did not suspend and open folder');
        hit('#pickerItems button');closePicker();window.testingSwitch=false;
        render(fake);studio();await sleep(400);
        render({...fake,phase:'review',changes:[],artifacts:[],reconnect_available:false});await sleep(300);
        document.getElementById('studio').contentWindow.postMessage({check:'unlocked'},'*');
        await sleep(350);
        if(!window.unlockVerified)throw Error('Project menu did not unlock after review');
        const active={...fake,phase:'active',workspace:{...fake.workspace,access:true}};
        render(active);gotoSection('session');clearInterval(pollTimer);pollTimer=null;
        studio();await sleep(400);
        window.testingSwitch=true;scene.postMessage({check:'activeFolder'},'*');await sleep(450);
        window.testingSwitch=false;
        if(inMenu||current.phase!=='active'||sectionName!=='session'||$('error').hidden)throw Error('Active folder tap failed to explain how to switch');
        hit('#stop');
        render({...active,visual_request:'preview'});await sleep(300);
        if($('workflowRequest').hidden||!$('workflowRequest').textContent.includes('AI needs your approval'))throw Error('Preview request not actionable');
        auditStack();render(active);
        await sleep(320);hit('#hubProviderPicker');auditStack();
        if(!$('handoffOptions').open)hit('#handoffOptions summary').click();
        await sleep(340);auditStack();
        checkRoute('#copyPrompt','qpeo://copy-project');
        checkRoute('#openWeb','qpeo://open-project-web');
        gotoSection('setup');await sleep(400);
        const readyHub={...active.hub,provider:'claude',label:'Claude',ready:true,oauth:true,bearer:true,url:'https://example.test/mcp',key:'test-key',pending:[]};
        // Exact reported regression: a restore notice + diagnostics above the pairing controls.
        render({...active,hub:readyHub,notice:'Draft restored. Runtime consent and connection must be renewed before execution.',prefs:{...active.prefs,auto:true}});
        clearInterval(pollTimer);pollTimer=null;await sleep(400);
        hit('#copyDiagnostics');hit('#hubProviderPicker');auditStack();
        checkRoute('#setupApp','qpeo://open-provider-app');
        checkRoute('#setupCopyPrompt','qpeo://copy-project');
        if(!$('hubOpen').textContent.includes('browser')||$('hubOpen').hasAttribute('target'))throw Error('Connector setup destination ambiguous');
        // Ready-after-pairing must stay on this screen, even with auto-open enabled.
        launchAI=true;drawSettings(current);await sleep(450);
        if(launchAI||sectionName!=='setup'||!location.href.includes('#test'))throw Error('Pairing redirected');
        render({...current,hub:{...readyHub,pending:[{id:'approval1',code:'TEST12',provider:'Claude'}]}});
        await sleep(400);message('Test approval notice');auditStack();
        render(active);gotoSection('session');clearInterval(pollTimer);pollTimer=null;await sleep(350);
        let completed=false,opened=false;
        const collect=e=>{if(e.data?.action==='provider')completed=true};
        window.addEventListener('message',collect);
        window.addEventListener('qpeo:provider-launch',()=>{opened=true},{once:true});
        hit('#openNow').click();
        await sleep(1500);
        window.removeEventListener('message',collect);
        if(!completed||!opened||document.body.classList.contains('inStudio'))throw Error('Provider launch animation or handoff failed');
        const reviewed={...fake,phase:'review',reconnect_available:true,changes:[{path:'index.html',new:false},{path:'style.css',new:true}],artifacts:[{path:'artifacts/renders/a.png',bytes:4096,saved:false},{path:'artifacts/renders/b.png',bytes:2048,saved:false},{path:'artifacts/env.glb',bytes:1024,saved:false,duplicate_of:'models/environment.glb'}]};
        render(reviewed);gotoSection('session');message('Review error test');await sleep(400);auditStack();
        if(document.querySelector('main').getBoundingClientRect().height<innerHeight*.8||$('apply').disabled||!$('apply').textContent.includes('2'))throw Error('Review layout or combined save wrong');
        const pathInputs=$('reviewArtifacts').querySelectorAll('input');
        if(pathInputs.length!==2||pathInputs[0].value!=='renders/a.png'||!$('reviewArtifacts').textContent.includes('models/environment.glb'))throw Error('Review paths or duplicate filtering wrong');
        hit('#changes button').click();await sleep(350);
        if($('diffBox').hidden||!$('diff').querySelector('.diffAdded')||!$('diff').querySelector('.diffRemoved'))throw Error('Source diff not displayed');
        hit('#closeDiff').click();await sleep(250);
        if(!$('diffBox').hidden)throw Error('Diff did not close');
        const completedState={...fake,phase:'complete',result:{applied:true,verified:true,files:['index.html'],backup:'backup.zip'},preview_available:true,preview_url:null};
        render(completedState);gotoSection('session');message('Save result diagnostic test');await sleep(400);auditStack();
        for(const phase of ['connecting','stopping']){
          render({...fake,phase});gotoSection('session');clearInterval(pollTimer);pollTimer=null;
          message('Connection diagnostic test');await sleep(380);auditStack();
        }
        render(original);gotoSection('new');await sleep(400);

        exclude('#gear','#hubProviderPicker','#langPicker','#exit','#pickFolder','#phoneFolder','#accountBox','#scope');
        hit('#studioHome').click();await sleep(650);
        const frame=document.getElementById('studio').contentWindow;
        frame.postMessage({check:'directSound'},'*');await sleep(250);
        if(window.directSoundVerified!==true||document.getElementById('studioSound').checked)throw Error('Direct mute not synced');
        frame.postMessage({check:'directSound'},'*');await sleep(250);
        if(window.directSoundVerified!==false||!document.getElementById('studioSound').checked)throw Error('Direct unmute not synced');
        frame.postMessage({check:'holdRecent'},'*');await sleep(1050);
        if(!window.holdVerified||document.getElementById('qpeoDialog').hidden||document.getElementById('dialogHeading').textContent!=='Moon')throw Error('Recent hold menu did not open');
        hit('#dialogContent .dialogOption').click();await sleep(350);
        hit('.dialogActions button:first-child').click();await sleep(350);
        hit('#dialogContent .dialogCancel').click();await sleep(300);
        if(!document.body.classList.contains('inStudio'))throw Error('Hold dismiss left home');
        await report(a);frame.postMessage({check:'folder'},'*')
      }
      if(a==='folder'){
        await sleep(650);auditStack();
        hit('#pickerRoots button');const folder=hit('#pickerItems button');
        const r=folder.getBoundingClientRect(),x=r.x+r.width/2,y=r.y+r.height/2;
        const p=type=>folder.dispatchEvent(new PointerEvent(type,{pointerId:31,pointerType:'touch',isPrimary:true,bubbles:true,clientX:x,clientY:y,button:0}));
        p('pointerdown');await sleep(700);p('pointerup');folder.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,detail:1}));await sleep(380);
        if(document.getElementById('qpeoDialog').hidden||document.getElementById('dialogHeading').textContent!=='Moon')throw Error('Picker hold menu did not open');
        hit('#dialogContent .dialogCancel').click();await sleep(200);
        if(pickerData.path!=='/Projects')throw Error('Hold also navigated folder');
        if(document.querySelectorAll('#pickerRoots button').length!==1)throw Error('Duplicate folder source');
        exclude('#hubProviderPicker','#name','#exit','#gear','#phoneFolder','#pickerCancel','#prepare');
        await next('setup')
      }
      if(a==='setup'){
        await sleep(650);auditStack();
        checkRoute('#setupApp','qpeo://open-provider-app');
        exclude('#name','#gear','#exit','#langPicker','#hubChat','#openSetup','#scope');
        hit('#accountBox summary');
        hit('#hubProviderPicker').click();await sleep(400);
        if(document.querySelectorAll('.dialogOption').length!==4)throw Error('Provider count');
        auditStack($('qpeoDialog'));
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
        await sleep(650);message('Test settings error');auditStack();message('');
        exclude('#hubProviderPicker','#accountBox','#pickFolder','#prepare','#login','#token','#gear');
        if($('extraTools').open||$('manualLinux').getBoundingClientRect().height)throw Error('Manual setup exposed');
        hit('#linuxGuide');hit('#extraTools summary').click();await sleep(380);
        hit('#manualLinux');hit('#cloudSetup');auditStack();
        hit('#extraTools summary').click();await sleep(300);
        drawHome({...current,runtime:{native_configured:true}});
        if(!$('linuxGuideTitle').textContent.includes('Open Qpeo Runtime'))throw Error('Missing returning user shortcut');
        drawHome(current);
        hit('#settingsDiagnostics');hit('#langPicker').click();await sleep(400);
        hit('.dialogOption:nth-child(2)').click();
        if(document.getElementById('lang').value!=='id')throw Error('Language selection failed');
        hit('#langPicker').click();await sleep(360);
        if(!window.qpeoBack()||!document.getElementById('qpeoDialog').hidden||document.body.classList.contains('inStudio'))throw Error('Dialog back failed');
        const check=document.getElementById('safe');check.scrollIntoView({block:'center'});await sleep(140);
        hit('#safe').click();if(!check.checked)throw Error('Toggle failed');
        document.getElementById('exit').scrollIntoView({block:'center'});await sleep(160);
        hit('#exit').click();await sleep(400);auditStack($('qpeoDialog'));hit('.dialogPrimary');hit('.dialogActions button:first-child').click();
        document.getElementById('langPicker').scrollIntoView({block:'center'});await sleep(180);
        hit('#langPicker').click();await sleep(375);hit('.dialogOption').click();
        if(document.getElementById('lang').value!=='en')throw Error('Same language test failed');
        if(!played)throw Error('No panel audio played');
        hit('#manageProjectSettings').click();await sleep(350);
        hit('#dialogContent .dialogOption').click();await sleep(350);
        hit('.dialogActions button:first-child').click();await sleep(350);
        hit('#dialogContent .dialogCancel').click();
        hit('#studioSound').click();await sleep(200);
        if(document.getElementById('studioSound').checked)throw Error('Sound checkbox stayed on');
        document.getElementById('studio').contentWindow.postMessage({check:'muted'},'*');await sleep(300);
        if(!window.mutedVerified)throw Error('Mute not verified');
        hit('#studioSound').click();await sleep(200);
        document.getElementById('studio').contentWindow.postMessage({check:'toggleLocked'},'*');await sleep(300);
        if(!window.lockedMuteVerified||document.getElementById('studioSound').checked)throw Error('Locked mute not synced');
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
            if request['action']=='suspend':events.append('suspended' if request.get('task')=='Keep draft task text' else 'lost-task')
            data=b'{"phase":"idle","recent":[{"name":"Moon","path":"/Moon"}],"prefs":{"language":"en","auto":false},"hub":{"provider":"gemini","label":"Gemini","pending":[],"ready":false,"running":false},"device":{"configured":true,"free":5000}}'
            if request['action']=='diff':
                data=json.dumps({"text":"--- index.html\n+++ index.html (staged)\n@@ -1 +1 @@\n-old\n+new","next_offset":None}).encode()
            if request['action']=='browse':
                data=b'{"roots":[{"name":"Projects","path":"/Projects"},{"name":"Android","permission_needed":true}],"path":"/Projects","label":"Projects","selectable":false,"items":[{"name":"Moon","path":"/Projects/Moon"}],"next_offset":null}'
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
        proc=subprocess.Popen([chrome,'--headless',*(['--no-sandbox'] if os.geteuid()==0 else []),'--disable-dev-shm-usage','--disable-background-networking','--no-first-run','--autoplay-policy=no-user-gesture-required','--window-size='+size,'--user-data-dir='+profile,'http://127.0.0.1:'+str(server.server_port)+"/#test"],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            until=time.monotonic()+85
            while time.monotonic()<until and proc.poll() is None and 'replayed' not in events and all(x in ('ready','suspended','new','folder','chatgpt','setup','settings','saved') for x in events):time.sleep(.15)
            if not events and proc.poll() is not None:raise AssertionError('Studio Chrome quit before launch')
            assert events==['ready','suspended','new','folder','chatgpt','setup','settings','saved','replayed'],events[:8]
            print('Studio: PASS (sandboxed Chrome, '+size+', visible hit targets, touch slide, distinct new/folder/AI/settings controls, provider, language, SFX, confirm cancel, back, save replay)')
        finally:
            if proc.poll() is None:proc.terminate();proc.wait(timeout=8)
            server.shutdown()
if __name__=='__main__':check()
