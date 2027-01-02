"""Touch-first Android home. Assets embedded locally from the owner's Sieve design."""
from qpeo_font import DATA as font
import json
import re

STUDIO=r"""
let studioFrame=null,studioRows=[],inMenu=true,sceneReady=false,sectionName='new',lastPhase='',pushedApproval=false;
const page=document.querySelector('main');
const phaseNames={new:['New project','Proyek baru'],folder:['Open folder','Buka folder'],settings:['Settings','Pengaturan'],setup:['AI connection','Koneksi AI'],prepared:['Start project','Mulai proyek'],active:['Active project','Proyek aktif'],connecting:['Connecting','Menghubungkan'],review:['Review edits','Tinjau edit'],complete:['Project result','Hasil proyek'],stopping:['Finishing','Menyelesaikan'],picker:['Choose folder','Pilih folder']};
const postScene=data=>studioFrame?.contentWindow?.postMessage(data,'*');
let menuKey='',menuRevision=0;
const canSuspendProject=d=>['prepared','review'].includes(d.phase)&&d.runtime?.state!=='pending';
const canSwitchProject=d=>d.phase==='idle'||d.phase==='complete'||(d.phase==='review'&&d.runtime?.state!=='pending'&&!d.changes?.length&&!d.artifacts?.some(a=>!a.saved&&!a.duplicate_of)&&!d.reconnect_available);
function sendMenu(menu){
 if(!current||!sceneReady)return;
 studioRows=(current.recent||[]).slice(0,6);
 const switchable=canSwitchProject(current);
 const resume=switchable?'':tr(...(phaseNames[current.phase]||phaseNames.active));
 const key=JSON.stringify([current.phase,resume,current.hub.label,current.workspace?.name,canSuspendProject(current),studioRows.map(f=>[f.name,f.path,f.draft,f.recovery])]);
 if(!menu&&key===menuKey)return;
 menuKey=key;menuRevision++;
 postScene({home:true,menu,revision:menuRevision,id:!en,provider:current.hub.label,names:studioRows.map(f=>f.name),resume,canSuspend:canSuspendProject(current),project:current.workspace?.name||''})
}
function togglePage(show){
 inMenu=!show;
 document.body.classList.toggle('inStudio',inMenu);
 page.inert=inMenu;
 if(studioFrame)studioFrame.inert=show;
 if(show)postScene({cmd:'sheet'});
 page.scrollTop=0;
}
function resetFolder(){
 $('folder').value='';$('share').value='';fileOptions.open=false;
 text('folderLabel',tr('Choose folder','Pilih folder'))
}
function suspendArgs(){return current?.phase==='prepared'?{task:taskField.value}:{}}
async function ensureSwitchable(){
 if(!current||locked)return false;
 if(current.phase==='idle')return true;
 // Show the working session before a network action, including error feedback.
 gotoSection('session');
 if(canSwitchProject(current))return !!await act('reset');
 if(canSuspendProject(current))return !!await act('suspend',suspendArgs());
 message(current.runtime?.state==='pending'?tr('A runtime job is still running. Finish or cancel it before switching.','Pekerjaan runtime masih berjalan. Selesaikan atau batalkan sebelum mengganti proyek.'):tr('Stop and review the current project before switching.','Hentikan dan tinjau proyek saat ini sebelum mengganti.'));
 return false
}
function browseExisting(){
 if(locked)return;pickerMode='existing';
 browse('~/Projects')
}
function studio(){
 if(providerLaunch)cancelProviderLaunch();
 message('');
 if(!sceneReady)return;
 if(pickerMode)closePicker();
 settings.open=false;settings.hidden=true;
 document.activeElement?.blur();
 togglePage(false);sendMenu(true);
}
function gotoSection(name){
 sectionName=name;message('');
 if(name==='new'||name==='folder')choose(name==='new'?'new':'existing');
 settings.hidden=name!=='settings';settings.open=!settings.hidden;
 togglePage(true);
 if(current)drawHome(current);
}
function paintPage(d){
 const state=pickerMode?'picker':sectionName==='settings'||sectionName==='setup'?sectionName:d.phase==='idle'?sectionName:d.phase;
 if(lastPhase!==state){
  lastPhase=state;page.dataset.screen=state;
  text('pageName',tr(...(phaseNames[state]||phaseNames.new)));
  page.scrollTop=0
 }
 for(const b of page.querySelectorAll('#menuFallback button')){
  const dest=b.dataset.dest;
  b.hidden=dest===sectionName||!!pickerMode||(dest==='session'&&d.phase==='idle')
 }
 if(inMenu&&sceneReady&&!providerLaunch)sendMenu(false);
 const folder=state==='folder'&&!!$('folder').value;
 $('prepare').hidden=state==='folder'&&!folder;
 fileOptions.hidden=!folder;
 $('pickerHint').hidden=state==='picker'&&pickerMode==='existing';
 if(state==='picker'&&pickerMode==='existing')text('pageName',tr('Open folder','Buka folder'));
 if(state==='folder')text('pageName',folder?tr('Choose files','Pilih file'):tr('Open folder','Buka folder'));
 if(d.visual_request&&d.phase==='active'&&inMenu&&sceneReady&&!d.hub?.pending?.length){sectionName='session';togglePage(true);drawHome(d);return}
 if(d.hub?.pending?.length&&!pushedApproval&&veilDialog.hidden){
  pushedApproval=true;cancelProviderLaunch();gotoSection('setup')
 }else if(!d.hub?.pending?.length)pushedApproval=false;
 if(sceneReady&&!page.dataset.ready){
  page.dataset.ready='1';sendMenu(false);
  if(d.phase!=='idle'||d.hub?.pending?.length){sectionName=d.hub?.pending?.length?'setup':'session';togglePage(true);drawHome(d)}
 }
 if(!inMenu&&d.phase==='idle'&&!pickerMode&&state==='folder')text('prepare',tr('Review files','Tinjau file'));
}
function fallbackMenu(){
 const nav=document.createElement('nav');nav.id='menuFallback';
 for(const dest of ['new','folder','setup','settings','session']){
  const b=dialogButton(tr(...(phaseNames[dest]||['Resume','Lanjutkan'])),async()=>{
   if(!current||locked)return;
   if(dest==='new'||dest==='folder'){
    if(!await ensureSwitchable())return;
    resetFolder();choose(dest==='new'?'new':'existing')
   }
   gotoSection(dest);if(dest==='folder')browseExisting()
  });
  b.dataset.dest=dest;nav.append(b)
 }
 page.querySelector('header').after(nav);
 document.body.classList.add('offlineScene');
 togglePage(true);gotoSection(current?.phase==='idle'?'new':'session')
}
function loadStudio(){
 const frame=document.createElement('iframe');
 studioFrame=frame;frame.id='studio';frame.title='Qpeo';frame.setAttribute('sandbox','allow-scripts');
 frame.allow='autoplay';frame.referrerPolicy='no-referrer';frame.src='/studio.html';
 document.body.classList.add('inStudio');page.inert=true;document.body.append(frame);
 setTimeout(()=>{if(!sceneReady){frame.remove();studioFrame=null;fallbackMenu();if(window.location.hash!=='#test')location.href='qpeo://scene-ready'}},9000)
}
window.qpeoBack=()=>{
 if(inMenu){postScene({cmd:'back'});return true}
 if(pickerMode){
  const leave=pickerMode==='existing'&&!$('folder').value;
  closePicker();if(leave&&sceneReady)studio();return true
 }
 if(sectionName==='folder'&&current.phase==='idle'&&fileOptions.open){fileOptions.open=false;return true}
 if(!sceneReady){if(sectionName==='setup'||sectionName==='settings'){gotoSection(mode==='new'?'new':'folder');return true}return false}
 studio();return true
};
window.addEventListener('message',async e=>{
 if(!studioFrame||e.source!==studioFrame.contentWindow||e.origin!=='null'||e.data?.qpeo!==true)return;
 const {action,index}=e.data;
 if(action==='provider'){finishProviderLaunch(index);return}
 if(action==='soundState'){if(typeof e.data.muted==='boolean')changeSound(e.data.muted);return}
 if(providerLaunch)return;
 if(action==='ready'){sceneReady=true;if(secret==='test')window.enterStudio();else location.href='qpeo://scene-ready';if(current)paintPage(current);return}
 if(action==='minimize'&&inMenu){location.href='qpeo://minimize';return}
 if(!current||!inMenu||!['resume','new','folder','setup','settings','recent','manage','project_context'].includes(action))return;
 if(locked){gotoSection('session');message(tr('Wait for the current operation to finish.','Tunggu operasi selesai.'));return}
 if(action==='resume'){gotoSection(current.phase==='idle'?'new':'session');cueUI('open');return}
 if(action==='settings'||action==='setup'){gotoSection(action);cueUI('open');return}
 // Resolve recent index against the exact shelf revision before any await.
 const recentAction=action==='recent'||action==='project_context';
 const selected=recentAction&&e.data.revision===menuRevision&&Number.isInteger(index)?studioRows[index]:null;
 if(recentAction&&!selected){sendMenu(true);postScene({cmd:'notice',text:tr('Project list changed. Tap again.','Daftar proyek berubah. Ketuk lagi.')});return}
 if(!await ensureSwitchable())return;
 if(action==='manage'||action==='project_context'){
  // Re-read a suspended entry so its draft cannot be deleted as an ordinary folder.
  const row=selected&&(current.recent||[]).find(r=>r.path===selected.path);
  await manageProjects(row||null);return
 }
 cueUI('open');
 if(action==='folder'||action==='recent'){
  resetFolder();choose('existing');gotoSection('folder');
  const f=action==='recent'&&((current.recent||[]).find(r=>r.path===selected.path)||selected);
  if(f?.draft){if(await act('restore_draft',{draft:f.draft}))gotoSection('session');return}
  if(f){setSelected('existing',f.path,f.name);$('prepareForm').requestSubmit()}
  else browseExisting();
  return
 }
 choose('new');gotoSection('new')
});
$('studioHome').onclick=()=>window.qpeoBack();
$('next').onclick=async()=>{if(await act('reset')){$('name').value='';$('share').value='';choose('new');studio()}};
$('back').onclick=async()=>{if(await act('discard'))studio()};
$('discard').onclick=async()=>{
 if(!await qpeoConfirm(tr('Discard unsaved source edits and generated outputs? Saved files are kept.','Buang perubahan source dan hasil yang belum disimpan? File tersimpan tetap ada.')))return;
 if(await act('discard'))studio()
};
settings.addEventListener('toggle',()=>{if(!settings.open&&sectionName==='settings'&&!inMenu)studio()});

"""
STYLE="""
:root{color-scheme:light;--base:#f8f5eb;--surface:#fffdf7;--line:#24211d33;--text:#1b1a1c;--ink:#1b1a1c;--muted:#605e56;--mint:#235d53;--amber:#993817}
body{background:radial-gradient(#42320a16 .85px,transparent 1px) center top/20px 20px,radial-gradient(ellipse at top,#fffdf6,#f5f1e6);min-height:100vh;font:520 15px/1.45 DM,system-ui,sans-serif}
main{max-width:580px;padding:16px 6vw 32px;padding-inline:min(6vw,30px)}
header{border:0;padding:0;margin:0 0 16px}.wordmark{font-size:36px;font-weight:900;letter-spacing:-2.6px}.wordmark span{color:#ef870f}
.status{margin-left:auto;font-size:12px;color:#34332f}.dot{background:#30957a}
.stagebar{display:none}
input,select,pre,textarea{background:#fffdf8;color:var(--ink);border-radius:11px}
button,a.action{border-radius:12px;letter-spacing:-.025em;transition:transform .14s}
button:active,a.action:active{transform:scale(.975)}
button.primary,a.primary,#prepare,#openNow{color:white;background:#1b1a1c;border-color:#1b1a1c}
.panel{background:#fffcf5e8;border-radius:16px}
#settings>summary,#recent label,.eyebrow{font-size:11px;text-transform:uppercase;letter-spacing:.14em;font-weight:800;color:var(--ink)}
#connectionHub>.panel{padding:0;background:transparent;border:0;margin:0 0 12px!important}
#connectionHub h2,#idle>h1,#idle>p,#parentHint,#newFields>label:nth-of-type(2){display:none}
#connectionHub .row{flex-direction:row;align-items:center}
#connectionHub select{font-weight:750;background:transparent;border:0;padding:7px 0;max-width:46%;min-height:44px}
#hubConnect{font-size:13px;padding:8px;min-height:42px}
#hubStatus{font-size:13px}#hubDetails{padding:0 2px}
#hubDetails>label{margin-top:10px}
#manage{margin-left:auto;min-height:38px;padding:5px 12px;font-size:13px;border-radius:22px}
#art{width:100%;height:auto;display:block;margin:0 auto 8px;max-width:400px}
#idle>.choices{margin:12px 0 0;border-block:1px solid var(--ink);gap:0}
#idle>.choices button{background:none;border:none;border-radius:0;font-size:16px;padding:12px 3px;min-height:54px;line-height:1.15;color:var(--muted)}
#idle>.choices button[aria-pressed=true]{color:var(--ink);box-shadow:inset 0 -3px var(--ink)}
#idle>.choices button[aria-pressed=true]:before{content:'';background:#ffbd14;width:10px;height:10px;border-radius:50%;flex:none}
textarea{background:#fffdf8!important}#name{font-size:17px;font-weight:600}
#pickParent{background:none;border:0;min-height:40px;padding:4px 0;margin:1px 0}
#pickParent em{font-size:13px;text-decoration:underline;color:var(--ink)}
#prepareForm>details{margin:6px 0 15px}
#prepare,#start{min-height:54px;font-size:17px}
#prepare:after,#openNow:after{content:'↗';font-size:21px;color:#ffca36;margin-left:auto}
#recent{margin-top:25px}#recent label{padding-bottom:10px;border-bottom:1px solid var(--ink);margin:0}
#recent button{background:none;border:0;border-bottom:1px solid var(--line);padding:11px 1px;border-radius:0;margin:0;min-height:50px;font-size:16px;justify-content:flex-start}
#recent button:before{content:'';flex:none;width:16px;height:13px;border-radius:3px;background:#ffbd14;box-shadow:inset 0 3px #efad00}
#recent button:after{content:'↗';margin-left:auto}
#recent button:nth-child(3n):before{background:#82d9c6;box-shadow:inset 0 3px #52b7a4}
#recent button:nth-child(3n+1):before{background:#95abfb;box-shadow:inset 0 3px #7185df}
#openNow{margin:8px 0 10px}
#activeTitle,h1{font-weight:800;letter-spacing:-.05em}
#scopeNote,#activePath{margin-bottom:10px}
#exit{background:none;border:none}
#hubPending:not(:empty){margin:8px 0}#hubPending button{margin-right:6px}
@media(max-height:690px){#art{max-width:250px}header{margin-bottom:4px}}
@media(prefers-reduced-motion:no-preference){#art{animation:arrive .42s ease-out}@keyframes arrive{from{opacity:0;transform:translateY(-10px)}}}

#studio{position:fixed;inset:0;width:100%;height:100%;border:0;z-index:500;background:#fff6dc}
body.inStudio{overflow:hidden}
body.inStudio main,body.booting main{visibility:hidden}
body.booting:before{content:"Qpeo.";font-size:48px;letter-spacing:-.08em;font-weight:900;position:fixed;inset:0;display:grid;place-items:center}
#studioHome{border:0;background:transparent;padding:0;min-height:44px;letter-spacing:-.075em}
#studioHome span{margin-left:-7px}
#art{display:none}
main{padding-top:12px}
header{border-bottom:1px solid var(--ink);padding-bottom:12px}
#connectionHub>.panel{border-bottom:1px solid var(--line);border-radius:0;padding:0 0 12px}
#manage{background:#ffce50;color:#211d15;border:0;font-weight:760}
#idle>.choices{margin-top:22px;border-top:0}
#idle>.choices button{font-weight:760;font-size:clamp(15px,4.8vw,20px)}
#activeTitle,#prepared h1,#review h1,#completeTitle{font-size:clamp(29px,8vw,42px);letter-spacing:-.065em;line-height:1.05;margin-top:26px}
#calls{font-size:32px;font-weight:850;letter-spacing:-.045em}
#active .panel:not(#legacyConnection),#prepared .panel,#completeBody{border:0;background:#ffe599;padding:20px 18px}
#active .panel p,#prepared .panel p{color:#45391b}
#active #stop{background:#211f20;color:white;border:0}
#prepare,#openNow{background:#211f20;color:white}
#settings{border-radius:20px;background:#fffdf6;padding:20px}
#settings>summary{font-size:15px;letter-spacing:.04em}
#settings h2{letter-spacing:-.04em}
#deviceInfo{font-size:14px}
#scopeCount{font-size:27px;font-weight:800}
#review pre{background:#fffefb}
#changes{overflow-wrap:anywhere}
#hubPending .panel{background:#c2f1de;border:0}
#recent .change{word-break:break-word}
#hubProvider{color:var(--ink)}
@media(prefers-reduced-motion:no-preference){main>section:not([hidden]){animation:arrive .24s ease-out}}
body{height:100dvh;overflow:hidden;background:#ffefce}
#studio{z-index:0;background:#ffefce}
main{position:fixed;z-index:2;inset:37% 3.5% 2.2%;max-width:620px;overflow:auto;overscroll-behavior:contain;scrollbar-width:none;border-radius:18px 18px 38px 16px;padding:0 5.6vw 24px;background:linear-gradient(123deg,#fffdef,#fff7df 80%,#f8e6be);box-shadow:0 3px 0 #d29353,0 8px 16px #54291638;transition:opacity .2s,transform .32s cubic-bezier(.18,.83,.23,1);transform-origin:bottom center}
body.inStudio main{opacity:0;transform:translateY(42px) rotate(-1deg);visibility:hidden}
header{position:sticky;top:0;z-index:5;background:#fffbea;margin:0 0 15px;padding:10px 0;gap:8px;border-bottom:1.5px solid}
#studioHome{border-radius:50%;height:40px;min-height:40px;width:40px;padding:0;background:#ffca43;color:#231b24;flex:none;border:0}
#studioHome svg{width:21px;height:21px}
#pageName{flex:1;font-size:clamp(18px,5.5vw,26px);line-height:1.05;letter-spacing:-.05em;font-weight:850}
#status,.stagebar,#idle>.choices,#idle>h1,#idle>p,#manage,#prepareForm>#newFields>label:nth-of-type(2){display:none!important}
#connectionHub>.panel{margin:0!important;padding:0;border:0}
main:is([data-screen=setup],[data-screen=settings])>section:not(#connectionHub),main:not([data-screen=setup]) #connectionHub{display:none!important}
#hubProvider{font-size:16px;min-height:42px}
#connectionHub .row{flex-direction:row}
#connectionHub .row>*{min-width:0}
#prepareForm label:not(.check),#settings label:not(.check),#hubDetails label,#recent label,#settings h2{font-size:11px;text-transform:uppercase;letter-spacing:.13em;font-weight:820;margin:12px 0 6px;color:#473724}
input,select,textarea{border:0;border-bottom:1px solid #6a523d77;border-radius:0;background:#fffefa91;padding:10px 8px;min-height:44px}
#name{font-size:21px;letter-spacing:-.04em}
#pickParent,#pickFolder,#phoneFolder,.change{font-size:15px;background:none;border:0;border-bottom:1px solid var(--line);border-radius:0;justify-content:space-between;padding:9px 1px}
#phoneFolder:after{content:'↗';font-size:20px}
#prepare,#openNow,#start,#apply,#savePrefs,#hubConnect,#stop,.primary{background:#24202a;color:#fffbed;border-radius:12px;border:0;min-height:48px;font-weight:720}
#start,#apply,#savePrefs,#hubConnect{background:#ffcb42;color:#23192b}
#settings,.panel,#prepared .panel,#completeBody,#active .panel:not(#legacyConnection){background:none;border:none;padding:0;border-radius:0;box-shadow:none}
#settings>summary,#prepared h1,#activeTitle,#review h1,#connecting h1,#stopping h1,#picker h1,#completeTitle{display:none}
#settings h2{border-bottom:1px solid var(--ink);padding-bottom:6px;margin-top:20px}
#settings p,#hubDetails p,#hubStatus,#workHint{font-size:14px}
#deviceInfo{font-variant-numeric:tabular-nums;padding:8px 0}
#calls,#scopeCount{font-size:32px;letter-spacing:-.055em;font-weight:840}
#scopeCount:before,#calls:before{content:'';display:inline-block;width:14px;height:14px;margin-right:10px;background:#ffb824;border-radius:50%;box-shadow:inset -3px -3px 3px #e76a16}
#calls:before{background:#68debe;box-shadow:inset -3px -3px 3px #159c86}
.path{font:740 17px/1.25 DM,system-ui;letter-spacing:-.035em}
.foot{padding-top:6px;margin-top:18px}
#connecting p:before,#stopping p:before{content:'';display:block;width:32px;height:32px;background:#ffbe26;border-radius:50%;margin:22px 0 14px;animation:hop .8s ease-in-out infinite alternate}
@keyframes hop{to{transform:translateX(52px) translateY(-8px)}}
@media(min-aspect-ratio:1/1){main{inset:6% 51% 6% 4%;padding-inline:3vw}}
@media(max-height:490px){main{inset:3%;max-width:580px}}
@media(prefers-reduced-motion:reduce){main,main *{transition:none!important;animation:none!important}}
.offlineScene main{inset:3%}.offlineScene #studioHome{display:none}
"""
STYLE+=r"""
/* The work surface is the back of a postcard from the bay. */
:root{--ink:#172f44;--text:#172f44;--muted:#58646a;--sea:#086b70;--paper:#fffae9;--gold:#ffc54a;--edge:#c7bb9d;--mint:#006964;--amber:#a83d2b}
body,button,input,textarea,select{font-family:DM,system-ui,sans-serif;-webkit-tap-highlight-color:transparent}
body{color:var(--ink)}
body.inStudio main{transform:translateY(12vh) rotate(1.3deg)}
main{inset:37% 3.4% 2%;padding:0 clamp(16px,5vw,26px) 14px;background:linear-gradient(115deg,#fffdf3,#fff7df);border:1px solid #825b3950;border-radius:18px 18px 32px 14px;box-shadow:0 4px 0 #cf974f,0 9px 14px #5534104a;transition:opacity .22s,transform .43s cubic-bezier(.19,.9,.23,1),visibility .23s}
main[data-screen=settings],main[data-screen=setup]{top:32%}
header{background:var(--paper);isolation:isolate;display:flex;padding:16px 0 10px;margin-bottom:14px;gap:12px;border-bottom:1px dashed var(--edge)}
header:before,.dialogPaper:before{content:'';position:absolute;inset:0 -40px auto;height:6px;background:repeating-linear-gradient(120deg,#137981 0 13px,#fff9df 13px 22px,#ec7851 22px 35px,#fff9df 35px 44px)}
header:before{left:0;right:0}
#pageName{font-size:clamp(20px,5.9vw,27px);letter-spacing:-.045em;color:var(--ink)}
#studioHome{height:42px;width:42px;min-height:42px;box-shadow:none;color:var(--ink)}
#studioHome{background:#ffcc56;box-shadow:0 3px #d98b2c}
button svg{pointer-events:none}
main button,main a.action,summary,#qpeoDialog button{touch-action:manipulation;transition:transform .18s cubic-bezier(.16,.83,.28,1.36),box-shadow .15s,background-color .2s;color:var(--ink);font-weight:720}
main button:not(:disabled):active,main a.action:active,#qpeoDialog button:active,summary:active{transform:translateY(2px) scale(.97);box-shadow:none!important}
main button:not(.change),main a.action{border-radius:13px}
main button:disabled{opacity:.48}
#login,#token,.copyrow button,#settings .row button,#preview,#hubOpen,#hubChat,#pickerChoose,#pickerCancel,#discard,#undo,#next,#manualUse,#createOAuth,#copyClientID,#copyClientSecret{background:#e6f1e9;color:#12585d;border:1px solid #b6dbca;box-shadow:0 2px #bcdacc;font-size:14px}
#prepare,#openNow,#start,#apply,#savePrefs,#hubConnect,#stop,main .primary{background:#ffc548;color:#222f3a;border:1px solid #f6af22;min-height:46px;box-shadow:0 3px #ce8329;font-weight:830}
#prepare,#openNow{background:#133e51;color:#fffbe8;border-color:#14374a;box-shadow:0 3px #082335}
#hubConnect{line-height:1.15;padding:8px 9px}
#hubRevoke,#hubStop,#stop{color:#913523;background:#ffe2cd;box-shadow:0 2px #d89976;border:none}
#exit{color:#993f28;font-weight:750;padding:8px 0}
#settings>.row{gap:9px;flex-direction:row;margin:10px 0 20px}
#settings>.row button{flex:1;display:flex;align-items:center;justify-content:center;gap:6px;padding:8px;line-height:1.12}
#settings h2{display:flex;align-items:center;gap:9px;text-transform:none;font-size:18px;font-weight:830;letter-spacing:-.04em;margin:18px 0 3px;padding:0;color:var(--ink);border:0}
#settings h2:first-of-type{margin-top:0}
#settings p,#hubDetails p,#hubStatus,#workHint{line-height:1.45;font-size:14px}
#settings #accountState{font-size:13px;color:#175f5b;font-weight:700;margin:3px 0 10px}
#settings .moreInfo{margin:4px 0 7px}
.moreInfo summary,#prepareForm details summary,#hubDetails details summary{list-style:none;font-size:14px;color:#19656a;padding:10px 0;font-weight:720;display:flex;align-items:center;justify-content:space-between}
summary::-webkit-details-marker{display:none}
.moreInfo summary:after,#prepareForm summary:after,#hubDetails summary:after{content:'+';font-size:21px;font-weight:520;line-height:1;transition:transform .23s}
details[open].moreInfo summary:after,#prepareForm details[open] summary:after,#hubDetails details[open] summary:after{transform:rotate(45deg)}
#settings .check,#prepareForm .check{display:flex;align-items:center;justify-content:space-between;gap:16px;margin:0;padding:12px 0;border-bottom:1px dashed var(--edge);font-size:15px;line-height:1.3;min-height:54px;font-weight:620}
.check input[type=checkbox]{appearance:none;order:2;display:block;position:relative;flex:0 0 48px;width:48px;min-height:28px;height:28px;margin:0;padding:0;border-radius:18px;background:#c8c4b7;box-shadow:inset 0 2px 2px #4d39242b;border:none;transition:background .2s}
.check input[type=checkbox]:after{content:'';position:absolute;left:3px;top:3px;width:22px;height:22px;border-radius:50%;background:#fffdf2;box-shadow:0 2px 2px #1d252747;transition:transform .28s cubic-bezier(.2,.9,.22,1.35)}
.check input[type=checkbox]:checked{background:#087c78}
.check input[type=checkbox]:checked:after{transform:translateX(20px);background:#ffda76}
#savePrefs{margin:17px 0 6px}
#deviceInfo{background:#173c50;color:#fff9d8;border-radius:14px;padding:14px;margin-top:10px;letter-spacing:.005em}
#name,#manualRedirect,#scope,#manualPath,#share,#hubDetails input{background:#fffdf6!important;border:1px solid #d4c7a8!important;border-radius:10px;padding:12px;color:var(--ink)}
#name{font-size:19px}
#name:focus,input:focus-visible,button:focus-visible,summary:focus-visible{outline:3px solid #138686;outline-offset:2px}
#pickParent,#pickFolder,#phoneFolder,#recent button,.change{min-height:48px;border-bottom:1px dashed #cbbf9f}
#phoneFolder{color:var(--sea)}
#prepareForm>details{margin-bottom:13px}
#hubProviderPicker,#langPicker{font-size:15px}
.paperSelect{display:flex;justify-content:space-between;align-items:center;min-height:46px;padding:8px 12px;border:1px solid #91c5b9;background:#e3f2e9;color:#10565b;gap:8px}
.paperSelect:after{content:'';width:8px;height:8px;border-right:2px solid;border-bottom:2px solid;transform:translateY(-2px) rotate(45deg);flex:none}
#langPicker{width:100%;margin-bottom:6px}
select[hidden],#qpeoDialog[hidden]{display:none!important}
#qpeoDialog{position:fixed;inset:0;margin:0;border:0;background:transparent;color:var(--ink);z-index:2147483646;width:100%;height:100%;max-width:none;max-height:none;padding:0 4% max(14px,env(safe-area-inset-bottom));display:flex;align-items:flex-end;justify-content:center;isolation:isolate;overflow:hidden}
#qpeoDialog::backdrop{background:transparent}
.dialogShade{position:absolute;inset:0;background:#08253688;animation:shadeIn .2s both}
.dialogPaper{box-sizing:border-box;position:relative;width:min(100%,470px);max-height:93%;overflow:auto;padding:17px 19px 18px;border-radius:20px 20px 30px 15px;background:#fff9e7;box-shadow:0 4px 0 #cb9247,0 14px 25px #071a3a55;animation:paperUp .3s cubic-bezier(.14,.86,.31,1.02) both}
.dialogGrip{width:36px;height:4px;margin:0 auto 14px;background:#d9c8a5;border-radius:4px}
#dialogHeading{display:flex;gap:10px;align-items:center;margin:0 0 16px;letter-spacing:-.045em;font-size:23px;line-height:1.15}
.dialogPaper p{margin:0 0 19px;line-height:1.5;color:#354755;font-size:16px}
.dialogPaper button{min-height:48px;background:none;border:0;border-radius:12px;font:700 16px DM,system-ui;color:var(--ink)}
.dialogOption{width:100%;display:flex;justify-content:flex-start;align-items:center;gap:12px;padding:10px 13px;margin-bottom:5px;text-align:left}
.dialogOption:before{content:'';flex:none;width:14px;height:14px;background:var(--stamp,#3e858d);border:2px solid #fff;border-radius:50%;box-shadow:0 0 0 1px #202b352b}
.dialogOption:nth-child(1){--stamp:#e37c4a}.dialogOption:nth-child(2){--stamp:#108875}.dialogOption:nth-child(3){--stamp:#657de2}
.dialogOption[aria-pressed=true]{background:#ffe093;box-shadow:0 2px #ebbe5c}
.dialogOption[aria-pressed=true]:after{content:'✓';margin-left:auto;font-weight:900;font-size:20px}
.dialogActions{display:flex;gap:9px}
.dialogActions button{flex:1;background:#ebe6d5}
.dialogActions .dialogPrimary{background:#ffca49;box-shadow:0 3px #cd8825}
.dialogPaper .dialogCancel{width:100%;border-top:1px dashed #c6b99c;border-radius:0;color:#416069;margin-top:5px}
.sieveIcon{flex:none;width:21px;height:21px;stroke:currentColor;fill:none;stroke-width:1.9;stroke-linecap:round;stroke-linejoin:round}
#dialogHeading .sieveIcon,#settings h2 .sieveIcon{background:#ffce59;width:34px;height:34px;padding:6px;border-radius:50%;transform:rotate(-7deg)}
#dialogHeading .sieveIcon{animation:stampIn .38s ease-out}
@keyframes stampIn{from{transform:rotate(-32deg) scale(.55)}to{transform:rotate(-7deg) scale(1)}}
@keyframes shadeIn{from{opacity:0}to{opacity:1}}
@keyframes paperUp{from{transform:translateY(44px) rotate(1deg);opacity:0}to{transform:none;opacity:1}}
@media(prefers-reduced-motion:no-preference){
 main[data-screen=settings] #settings[open]>.row,main[data-screen=settings] #settings[open]>.check,details[open].moreInfo p,main details[open]:not(#settings)>:not(summary){animation:arrive .28s ease-out both}
 main[data-screen=settings] #settings[open]>.check:nth-of-type(3){animation-delay:.05s}
 main[data-screen=settings] #settings[open]>.check:nth-of-type(4){animation-delay:.09s}
}
@media(min-aspect-ratio:1/1){main,main[data-screen=settings],main[data-screen=setup]{inset:5% 51% 5% 3%}}
@media(max-height:530px){main,main[data-screen=settings],main[data-screen=setup]{inset:2% 4%}}
@media(prefers-reduced-motion:reduce){#qpeoDialog *,main *,main *:after{animation:none!important;transition:none!important}}

"""
STYLE+=r"""
#projectTask{width:100%;box-sizing:border-box;background:#fffdf6;border:1px solid #d4c7a8;border-radius:12px;padding:12px;color:var(--ink);font:inherit;resize:vertical;min-height:86px;margin-bottom:12px}
#prepared label[for=projectTask]{display:block;font-size:15px;font-weight:800;margin:8px 0}
#workspaceScope,#accessStatus,#handoffNote{font-size:14px;color:#27565b;line-height:1.4;overflow-wrap:anywhere}
#workspaceScope,#accessStatus{background:#dcefe5;padding:10px 12px;border-radius:9px}
#activePath,#selectedPath{overflow-wrap:anywhere}
@media(min-width:600px) and (max-aspect-ratio:1/1){
 main,main[data-screen=setup],main[data-screen=settings]{inset:30% max(5%,calc((100% - 700px)/2)) 3%;max-width:none;padding-inline:26px}
 #pageName{font-size:28px}
}
@media(min-width:720px) and (min-aspect-ratio:1001/1000){
 main,main[data-screen=setup],main[data-screen=settings]{inset:5% 51% 5% 3%;max-width:none;padding-inline:clamp(18px,2.5vw,35px)}
 #pageName{font-size:clamp(23px,2.8vw,32px)}
}
@media(max-height:530px) and (min-aspect-ratio:1001/1000){
 main,main[data-screen=setup],main[data-screen=settings]{inset:3% 47% 3% 2%;max-width:none;padding-inline:15px}
}
#menuFallback{display:flex;flex-wrap:wrap;gap:8px}#menuFallback button{font-size:14px}
main:not([data-screen=setup]) #connectionHub,main:not([data-screen=settings]) .foot,
#recent,#hubChat,#pickerCancel,#manualEntry:not([open])>*:not(summary){display:none!important}
#connectionHub #accountBox{margin:16px 0 8px;border-top:1px dashed var(--edge);padding-top:8px}
#accountBox summary,#manualEntry summary{display:flex;align-items:center;gap:10px;cursor:pointer;list-style:none;color:var(--sea);font-size:16px;font-weight:740;padding:10px 0}
#accountBox summary:after,#manualEntry summary:after{content:'+';margin-left:auto;font-size:20px}
#accountBox[open] summary:after,#manualEntry[open] summary:after{content:'−'}
#accountBox p{font-size:14px}
#accountBox .row button{flex:1;justify-content:center}
#pickerRoots:empty{display:none}
#pickerRoots button{display:flex;align-items:center;justify-content:space-between;width:100%;background:#d5eee4;color:#0d5357;min-height:48px;padding:0 14px}
#pickerRoots button:after{content:'↗';font-size:20px}
#pickerChoose{width:100%}
#settings #scope{margin:0 0 16px}
#setupHint{font-size:14px;color:var(--sea);line-height:1.4}
#accountBox .sieveIcon{width:24px;height:24px}
#pickFolder span{overflow-wrap:anywhere}
#prepareForm #newFields>label:nth-of-type(2){display:block!important}
#hubProviderPicker{flex:1}
.providerChoice{display:flex;gap:12px;align-items:center;margin:12px 0}.providerChoice span{font-size:13px;font-weight:700}.providerChoice .paperSelect{min-width:140px}
#settings[open] label[for=langPicker]{margin-top:0}
#pickerCurrent{overflow-wrap:anywhere}

#qpeoDialog .dialogOption,#qpeoDialog .dialogActions button{touch-action:none}
@media(max-height:490px){#qpeoDialog .dialogOption{touch-action:pan-y}}
main :is(button,summary,.check,a.action),.dialogPaper button{-webkit-tap-highlight-color:transparent}
main .tracking:not(:disabled),#qpeoDialog button.tracking{background-color:#b7eedc;color:#123e46;box-shadow:0 3px #64b8ae;border-radius:13px}
#qpeoDialog .dialogOption.tracking{box-shadow:inset 4px 0 var(--stamp,#15777d),0 3px #71c5b5}
#qpeoDialog .dialogOption.tracking[aria-pressed=false]:after{content:"➜";margin-left:auto;color:#126e73}
#qpeoDialog .dialogPrimary.tracking,#exit.tracking{background:#ffd59e;color:#80391b;box-shadow:0 3px #df9b56}
@media(prefers-reduced-motion:no-preference){
 main .tracking,.dialogPaper button.tracking{animation:touchPop .24s cubic-bezier(.18,.76,.26,1) both}
 .tracking .sieveIcon,.tracking svg,.dialogOption.tracking:before,.paperSelect.tracking:after{animation:tiltInk .29s ease-out}
 #accountBox[open]>:not(summary){animation:unfold .28s ease-out;transform-origin:top}
}
@keyframes tiltInk{40%{scale:1.24;rotate:-16deg}75%{rotate:6deg}}
@keyframes touchPop{0%{translate:0 0}53%{translate:0 -3px;scale:1.016}100%{translate:0 -1px}}
@keyframes unfold{0%{opacity:0;transform:translateY(-7px) scaleY(.94)}}
"""
JS=r"""
const en=document.documentElement.lang==='en', tr=(a,b)=>en?a:b;
const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
try{const font=new FontFace('DM',bytes(FONTDATA),{weight:'100 1000'});font.load().then(f=>document.fonts.add(f)).catch(()=>{})}catch{}
const settings=$('settings'),hub=$('connectionHub');
let launchProject=false, providerLaunch=null, launchWorkspace=null;
function cancelProviderLaunch(){
 if(!providerLaunch)return false;
 clearTimeout(providerLaunch.timer);providerLaunch=null;
 gotoSection('session');return true
}
function finishProviderLaunch(id){
 if(!providerLaunch||providerLaunch.id!==id)return;
 const launch=providerLaunch;clearTimeout(launch.timer);providerLaunch=null;
 gotoSection('session');
 if(!current?.workspace?.access||current.workspace.id!==launch.workspace||current.hub.provider!==launch.provider)return;
 if(secret==='test')window.dispatchEvent(new CustomEvent('qpeo:provider-launch',{detail:launch.provider}));
 else location.href='qpeo://open-project'
}
function beginProviderLaunch(){
 if(providerLaunch||!current?.workspace?.access)return;
 const id=String(performance.now()),h=current.hub;
 providerLaunch={id,workspace:current.workspace.id,provider:h.provider,timer:null};
 if(!sceneReady||!studioFrame||h.provider==='custom'){finishProviderLaunch(id);return}
 togglePage(false);
 postScene({cmd:'launch-provider',id,label:h.label});
 providerLaunch.timer=setTimeout(()=>finishProviderLaunch(id),8000)
}
$('openNow').onclick=e=>{e.preventDefault();beginProviderLaunch()};
function localAction(id,label,uri){
 const a=document.createElement('a');a.id=id;a.className='action wide';a.textContent=label;a.href=uri;a.onclick=e=>{if(secret==='test'){e.preventDefault();window.dispatchEvent(new CustomEvent('qpeo:native-route',{detail:uri}))}};return a
}
const promptActions=document.createElement('div');promptActions.className='runtimeControls';
const copyPrompt=localAction('copyPrompt',tr('Copy project prompt only','Salin prompt proyek saja'),'qpeo://copy-project');
const openWeb=localAction('openWeb',tr('Copy prompt & open web chat','Salin prompt & buka chat web'),'qpeo://open-project-web');
promptActions.append(copyPrompt,openWeb);
const handoffOptions=document.createElement('details');handoffOptions.id='handoffOptions';
const handoffSummary=document.createElement('summary');handoffSummary.textContent=tr('Other ways to open','Opsi lain');
handoffOptions.append(handoffSummary,promptActions);

const setupActions=document.createElement('div');setupActions.className='runtimeControls';
const setupApp=localAction('setupApp',tr('Open AI app','Buka aplikasi AI'),'qpeo://open-provider-app');
const setupCopy=localAction('setupCopyPrompt',tr('Copy active project prompt','Salin prompt proyek aktif'),'qpeo://copy-project');
setupActions.append(setupApp,setupCopy);
$('hubDetails').before(setupActions);
$('hubDetails').before($('hubPending'));
$('recent').hidden=true;
$('pickerCancel').hidden=true;
$('activePath').after($('openNow'));
const fileOptions=$('prepareForm').querySelector('details');
fileOptions.querySelector('summary').textContent=tr('Limit shared files','Batasi file yang dibagikan');
const manual=document.createElement('details');
manual.id='manualEntry';
manual.innerHTML='<summary></summary>';
manual.firstChild.textContent=tr('Enter a path','Masukkan jalur');
const pathInput=$('manualPath');
pathInput.setAttribute('aria-label',manual.firstChild.textContent);
manual.append(pathInput.closest('.copyrow'));
fileOptions.querySelector('label[for=manualPath]').remove();
$('picker').append(manual);
$('manualUse').onclick=()=>{
 const path=$('manualPath').value.trim();
 if(!path||!pickerMode)return;
 setSelected(pickerMode,path,path);closePicker()
};
const syncFolder=setSelected;
setSelected=function(kind,path,label){
 if(kind==='existing'&&path!==$('folder').value){$('share').value='';fileOptions.open=false}
 syncFolder(kind,path,label);
 if(kind==='existing'){$('prepare').hidden=!path;fileOptions.hidden=!path}
};
$('pickFolder').querySelector('em').textContent=tr('Change','Ubah');
$('pickFolder').onclick=browseExisting;
$('savePrefs').before(fileOptions.querySelector('label[for=scope]'),$('scope'));
$('readonly').closest('label').hidden=true;
$('scope').required=true;
const taskLabel=document.createElement('label'),taskField=document.createElement('textarea');
taskField.id='projectTask';taskField.rows=3;taskField.maxLength=2400;
taskField.placeholder=tr('e.g. Build a responsive game with touch controls…','mis. Buat game responsif dengan kontrol sentuh…');
taskLabel.htmlFor=taskField.id;taskLabel.textContent=tr('What should the AI work on? (optional)','Apa yang ingin AI kerjakan? (opsional)');
const intro=document.createElement('p');intro.id='workspaceScope';
const access=document.createElement('p');access.id='accessStatus';
const handoffNote=document.createElement('p');handoffNote.id='handoffNote';
const visualPreview=document.createElement('a');visualPreview.className='action wide';visualPreview.href='qpeo://visual-preview';visualPreview.textContent=tr('Preview & share visual','Pratinjau & bagikan visual');
visualPreview.id='visualPreview';visualPreview.style.margin='8px 0';
const runtimeSettings=document.createElement('div');runtimeSettings.id='workOptions';
const managedConfig=localAction('linuxGuide','','qpeo://native-managed');
const nativeConfig=localAction('manualLinux','','qpeo://native-config');
const runtimeConfig=localAction('cloudSetup','','qpeo://runtime-config');
const extraTools=document.createElement('details');extraTools.id='extraTools';
const extraLabel=document.createElement('summary');extraLabel.textContent=tr('Other ways to run code','Cara lain menjalankan kode');
extraTools.append(extraLabel,nativeConfig,runtimeConfig);
runtimeSettings.append(managedConfig,extraTools);
settings.append(runtimeSettings);
function runtimeControl(id){
 const wrap=document.createElement('div');wrap.className='panel runtimeControls';
 const label=document.createElement('p');label.id=id+'State';
 const btn=document.createElement('button');btn.id=id;btn.type='button';btn.className='wide';
 btn.onclick=()=>{
   if(locked||!current?.runtime)return;
   const rt=current.runtime,workspace=current.workspace?.id;
   openDialog(tr('Local execution','Eksekusi lokal'),'confirm');
   const info=document.createElement('p');
   info.textContent=tr('Allow AI to run project code, use assets and receive project frames on request without tapping Share. Trusted Linux also grants access to the companion filesystem and network.','Izinkan AI menjalankan kode proyek, memakai aset, dan menerima gambar proyek saat diminta tanpa tombol Bagikan. Linux tepercaya juga memberi akses ke file dan jaringan companion.');
   const group=document.createElement('div');group.className='runtimeControls';
   function choice(title,mode,enable){
    group.append(dialogButton(title,async()=>{
      closeDialog();
      if(current?.workspace?.id!==workspace||locked)return;
      const ok=await act('runtime_enable',{enable,mode,confirm:enable});
      failure.hidden=ok||mode!=='native'||!enable;
      if(!failure.hidden){repair.hidden=false;failure.textContent=$('error').textContent;repair.scrollIntoView({block:'center'})}
    },'dialogOption'))
   }
   if(rt.native_configured&&!rt.native_enabled)choice(rt.local_enabled?tr('Add trusted Linux','Tambahkan Linux tepercaya'):tr('Allow all · including Linux','Izinkan semua · termasuk Linux'),'native',true);
   if(!rt.local_enabled)choice(tr('Python, JS & WebView only','Hanya Python, JS & WebView'),'local',true);
   if(rt.native_enabled)choice(tr('Turn off Linux only','Matikan Linux saja'),'native',false);
   if(rt.local_enabled)choice(tr('Turn off local execution','Matikan eksekusi lokal'),'local',false);
   if(!rt.native_enabled)group.append(localAction(id+'Connect',rt.native_configured?tr('Reconnect Linux','Sambungkan ulang Linux'):tr('Set up Linux','Siapkan Linux'),'qpeo://native-managed'));
   $('dialogContent').append(info,group,dialogButton(tr('Cancel','Batal'),()=>closeDialog(),'dialogCancel'))
 };
 const cloud=document.createElement('button');cloud.id=id+'Cloud';cloud.type='button';cloud.className='wide secondary';
 cloud.onclick=async()=>{
   const enable=!current?.runtime?.cloud_enabled;
   if(enable&&!await qpeoConfirm(tr('Explicitly upload selected source to your configured cloud runner? Cloud costs or limits may apply.','Unggah sumber terpilih ke cloud runner yang kamu atur? Biaya atau batas cloud mungkin berlaku.')))return;
   await act('runtime_enable',{enable,mode:'cloud',confirm:enable});
 };
 const failure=document.createElement('p');failure.hidden=true;failure.setAttribute('role','alert');failure.className='runtimeFailure';
 const repair=localAction(id+'Repair',tr('Reconnect Qpeo Runtime','Sambungkan ulang Qpeo Runtime'),'qpeo://native-managed');
 repair.hidden=true;
 wrap.append(label,btn,failure,repair,cloud);return wrap;
}
function artifactPanel(id){
 const box=document.createElement('div');box.className='panel';box.id=id;box.hidden=true;
 return box;
}
const suspendButton=document.createElement('button');
suspendButton.type='button';suspendButton.className='wide secondary';suspendButton.textContent=tr('Suspend & switch project','Tunda & ganti proyek');
suspendButton.onclick=async()=>{if(await act('suspend',suspendArgs()))studio()};
$('reviewNote').after(suspendButton);
const suspendPrepared=suspendButton.cloneNode(true);suspendPrepared.onclick=suspendButton.onclick;
$('back').parentElement.after(suspendPrepared);
const draftList=document.createElement('div');draftList.className='runtimeControls';draftList.hidden=true;
$('prepareForm').before(draftList);
const recoveryIdle=document.createElement('div'),recoveryComplete=document.createElement('div');
recoveryIdle.id='folderRecoveryIdle';recoveryComplete.id='folderRecoveryComplete';
for(const box of [recoveryIdle,recoveryComplete]){box.className='runtimeControls';box.hidden=true}
$('prepareForm').before(recoveryIdle);$('complete').prepend(recoveryComplete);
function drawRecovery(d){
 for(const box of [recoveryIdle,recoveryComplete]){
  const rows=(d.folder_recoveries||[]).filter(r=>box===recoveryIdle?d.phase==='idle':d.phase==='complete');
  box.hidden=!rows.length;box.replaceChildren();
  if(!rows.length)continue;
  const p=document.createElement('p');p.textContent=tr('Interrupted folder save. Retry only if the original files still match the reviewed revisions.','Penyimpanan folder terputus. Ulangi hanya jika file asli masih cocok dengan revisi yang ditinjau.');box.append(p);
  for(const r of rows){
   const b=document.createElement('button');b.type='button';b.textContent=tr('Retry save · ','Ulangi simpan · ')+r.label;
   b.disabled=locked;b.onclick=async()=>{if(await qpeoConfirm(tr('Retry the reviewed folder save? Qpeo will refuse changed files.','Ulangi penyimpanan folder yang ditinjau? Qpeo akan menolak file yang berubah.')))await act('folder_recover',{path:r.path,confirm:true})};
   box.append(b);
  }
 }
}
const diagnosticLink=document.createElement('a');
diagnosticLink.id='copyDiagnostics';diagnosticLink.className='action wide';diagnosticLink.href='qpeo://copy-diagnostics';diagnosticLink.textContent=tr('Copy safe diagnostics','Salin diagnostik aman');diagnosticLink.hidden=true;
$('error').after(diagnosticLink);
const manageButton=document.createElement('button');manageButton.type='button';manageButton.className='wide';manageButton.id='manageProjectSettings';manageButton.textContent=tr('Manage projects','Kelola proyek');manageButton.onclick=()=>manageProjects();settings.append(manageButton);
const settingsDiagnostic=diagnosticLink.cloneNode(true);
settingsDiagnostic.id='settingsDiagnostics';settingsDiagnostic.hidden=false;settings.append(settingsDiagnostic);
const originalMessage=message;
message=function(value){originalMessage(value);diagnosticLink.hidden=!value};

const outputPaths=new Map();
let outputWorkspace;
const toSave=a=>!a.saved&&!a.duplicate_of;
const outputName=a=>a.saved?(a.destination||a.path):(outputPaths.get(a.path)??a.destination??a.path.replace(/^artifacts\//,''));
const targets=rows=>Object.fromEntries(rows.map(a=>[a.path,outputName(a)]));
$('apply').onclick=async()=>{
 if(locked||current?.phase!=='review')return;
 const pending=(current.artifacts||[]).filter(toSave), outputs=pending.map(r=>r.path),destinations=targets(pending);
 const workspace=current.workspace?.id;
 const prompt=outputs.length?tr('Save source changes and these outputs to the project? Existing outputs stay intact.','Simpan perubahan dan hasil ini ke folder proyek? File hasil yang sudah ada tidak ditimpa.')+'\n'+Object.values(destinations).join('\n'):tr('Finish and save reviewed changes?','Selesaikan dan simpan perubahan?');
 if(await qpeoConfirm(prompt)&&workspace===current?.workspace?.id)await act('apply',{workspace,outputs,destinations});
};
const reconnectButton=document.createElement('button');
reconnectButton.type='button';reconnectButton.className='primary wide';reconnectButton.textContent=tr('Reconnect & resume project','Hubungkan & lanjutkan proyek');
reconnectButton.onclick=()=>act('resume');
$('reviewNote').after(reconnectButton);
const activeArtifacts=artifactPanel('activeArtifacts'),reviewArtifacts=artifactPanel('reviewArtifacts');
$('stop').parentElement.before(activeArtifacts);
$('changes').after(reviewArtifacts);
let lastArtifactKey='';
function drawArtifacts(d){
 if(d.workspace?.id!==outputWorkspace||d.phase==='idle'){outputPaths.clear();outputWorkspace=d.workspace?.id}
 const key=JSON.stringify([d.phase,d.workspace?.id,d.artifacts||[]]);if(key===lastArtifactKey)return;lastArtifactKey=key;
 for(const box of [activeArtifacts,reviewArtifacts]){
   const rows=d.artifacts||[];box.hidden=!rows.length||!['active','review'].includes(d.phase);box.replaceChildren();
   if(box.hidden)continue;
   const title=document.createElement('h2');title.textContent=tr('Generated outputs','Hasil runtime');box.append(title);
   const note=document.createElement('p');note.textContent=tr('Edit each path relative to the project, e.g. animation/final.mp4. Unchanged inputs are skipped.','Atur lokasi di dalam proyek, misalnya animation/final.mp4. Salinan aset asli dilewati.');box.append(note);
   const pending=rows.filter(toSave);
   if(pending.length>1){
      const saveAll=document.createElement('button');saveAll.className='primary wide';saveAll.textContent=tr('Save all '+pending.length+' staged files','Simpan '+pending.length+' file sementara');
      saveAll.onclick=async()=>{const destinations=targets(pending);if(await qpeoConfirm(tr('Save all listed staged files into the selected project? Existing files will not be overwritten.','Simpan semua file sementara ke proyek? File yang ada tidak akan ditimpa.')+'\n'+Object.values(destinations).join('\n')))await act('artifact_save_all',{confirm:true,destinations,workspace:d.workspace?.id})};
      box.append(saveAll);
   }
   for(const a of rows){
      const p=document.createElement('p');p.textContent=(a.duplicate_of?tr('Skipped · same as ','Dilewati · sama dengan ')+a.duplicate_of:outputName(a))+' · '+(a.bytes/1024).toFixed(1)+' KiB'+(a.saved?' · '+tr('Saved','Tersimpan'):'');box.append(p);
      if(a.saved||a.duplicate_of)continue;
      const dest=document.createElement('input');dest.type='text';dest.maxLength=180;
      dest.setAttribute('aria-label',tr('Project output path','Lokasi hasil di proyek'));
      dest.value=outputName(a);dest.oninput=()=>outputPaths.set(a.path,dest.value);
      box.append(dest);
      const row=document.createElement('div');row.className='row';
      const save=document.createElement('button');save.textContent=tr('Save file','Simpan file');save.className='primary';
      save.onclick=async()=>{const destination=dest.value;if(await qpeoConfirm(tr('Create this file in the project? Existing files will not be overwritten.','Buat file ini di proyek? File yang ada tidak akan ditimpa.')+'\n'+destination))await act('artifact_save',{path:a.path,destination,confirm:true,workspace:d.workspace?.id});};
      const drop=document.createElement('button');drop.textContent=tr('Discard output','Buang hasil');
      drop.onclick=async()=>{if(await qpeoConfirm(tr('Discard this staged output?','Buang hasil sementara ini?')+'\n'+a.path))await act('artifact_discard',{path:a.path,confirm:true});};
      row.append(save,drop);box.append(row);
   }
 }
}
const runtimePrepared=runtimeControl('runtimePreparedButton');
const runtimeActive=runtimeControl('runtimeActiveButton');
const workflowRequest=document.createElement('div');
workflowRequest.id='workflowRequest';workflowRequest.className='workflowRequest';workflowRequest.hidden=true;
const requestTitle=document.createElement('strong'),requestBody=document.createElement('p');
const requestAction=document.createElement('button');requestAction.className='primary wide';requestAction.type='button';
requestAction.onclick=()=>{if(current?.visual_request==='preview')location.href='qpeo://visual-preview';else if(!locked)$('runtimeActiveButton').click()};
workflowRequest.append(requestTitle,requestBody,requestAction);
$('openNow').before(workflowRequest);
const reviewTitle=document.createElement('h2');reviewTitle.id='reviewFilesTitle';reviewTitle.textContent=tr('Source changes','Perubahan source');$('changes').before(reviewTitle);
const diffClose=document.createElement('button');diffClose.type='button';diffClose.id='closeDiff';diffClose.className='wide';diffClose.textContent=tr('Close file diff','Tutup perbandingan file');
diffClose.onclick=()=>{$('diffBox').hidden=true;$('changes').scrollIntoView({block:'nearest'})};
$('diffBox').append(diffClose);
const oldShowDiff=showDiff;
showDiff=async function(path,offset){
 await oldShowDiff(path,offset);
 if($('diffBox').hidden)return;
 const source=$('diff').textContent;
 $('diff').replaceChildren();
 const lines=source.split('\n');
 for(const [i,line] of lines.entries()){
  const row=document.createElement('span');row.className=line.startsWith('+++')||line.startsWith('---')?'diffHeader':line.startsWith('+')?'diffAdded':line.startsWith('-')?'diffRemoved':line.startsWith('@@')?'diffHeader':'diffContext';
  row.textContent=line+(i<lines.length-1?'\n':'');$('diff').append(row)
 }
 if(!offset)$('diffBox').scrollIntoView({block:'start',behavior:'smooth'});
};


const trust=document.createElement('button');trust.type='button';trust.className='wide';trust.id='trustWorkspace';
trust.onclick=async()=>{
 const w=current.workspace;
 if(!w||w.readonly||locked)return;
 if(!w.trusted&&!await qpeoConfirm(tr('Apply AI edits directly to this folder on future sessions? Backups stay enabled.','Langsung simpan edit AI ke folder ini juga di sesi berikutnya? Backup tetap aktif.')))return;
 await act('trust_workspace',{workspace:w.id,enable:!w.trusted,confirm:true});
};
$('start').parentElement.before(intro,trust,taskLabel,taskField,runtimePrepared);
$('activePath').after(access);
handoffOptions.append(handoffNote);
$('openNow').after(handoffOptions,visualPreview,runtimeActive);
const startCopy=document.createElement('button');startCopy.type='button';startCopy.id='startCopy';startCopy.className='wide';
startCopy.textContent=tr('Copy prompt without starting','Salin prompt tanpa mulai');
startCopy.onclick=async()=>{
 if(locked||current.phase!=='prepared')return;
 const id=current.workspace.id;
 try{
  const draft=await api('draft_prompt',{workspace:id,task:taskField.value});
  if(current.phase!=='prepared'||current.workspace.id!==id)return;
  let copied=false;
  try{await navigator.clipboard.writeText(draft.prompt);copied=true}catch{}
  if(!copied){
   const area=document.createElement('textarea');area.value=draft.prompt;area.readOnly=true;
   $('prepared').append(area);area.select();try{copied=document.execCommand('copy')}finally{area.remove()}
  }
  if(!copied)throw Error(tr('Clipboard unavailable','Tidak bisa menyalin'));
  startCopy.textContent=tr('Copied · Access still off','Tersalin · Akses masih mati');
  setTimeout(()=>startCopy.textContent=tr('Copy prompt without starting','Salin prompt tanpa mulai'),2400)
 }catch(e){message(e.message)}
};
const startRow=$('start').parentElement;
const nativeChat=document.createElement('button');
nativeChat.className='wide';nativeChat.type='button';
nativeChat.textContent=tr('Native chat · no tunnel','Chat native · tanpa tunnel');
nativeChat.onclick=async()=>{
 if(locked||current.phase!=='prepared')return;
 const workspace=current.workspace.id;
 if(!await qpeoConfirm(tr('Allow automatic tools and sending results to this AI until Stop? Selected files and runtime output may be sent. Only use trusted projects.','Izinkan eksekusi dan kirim hasil otomatis ke AI ini sampai Stop? Isi file terpilih dan output runtime bisa terkirim. Gunakan proyek tepercaya saja.')))return;
 if(await act('native_chat',{task:taskField.value,workspace,confirm:true}))location.href='qpeo://open-project'
};
$('selectedPath').after(nativeChat,startRow,startCopy);
startRow.id='startRow';

const setupHint=document.createElement('p');
setupHint.id='setupHint';$('start').parentElement.before(setupHint);
let taskViewKey='';
function drawHome(d){
 const taskKey=(d.workspace?.id||'')+':'+d.phase;
 if(d.phase==='prepared'&&taskViewKey!==taskKey)taskField.value=d.task||'';
 taskViewKey=taskKey;
 manageButton.disabled=locked;
 drawArtifacts(d);drawRecovery(d);
 const request=d.visual_request;
 workflowRequest.hidden=d.phase!=='active'||!request;
 if(request){
  requestTitle.textContent=tr('AI needs your approval','AI menunggu persetujuan');
  requestAction.textContent=request==='preview'?tr('Open preview','Buka pratinjau'):tr('Review runtime permission','Tinjau izin runtime');
  requestBody.textContent=request==='preview'?tr('Open Preview & share visual below. The AI can continue independent work.','Buka Pratinjau & bagikan visual di bawah. AI bisa melanjutkan pekerjaan lain.'):tr('Review the requested runtime below: ','Tinjau runtime yang diminta di bawah: ')+request.replace('_runtime','');
 }
 if(d.phase==='complete'&&d.result?.outputs?.length){
   let list=$('savedOutputPaths');
   if(!list){list=document.createElement('p');list.id='savedOutputPaths';list.style.whiteSpace='pre-wrap';$('completeBody').append(list)}
   list.textContent=tr('Saved outputs','Hasil tersimpan')+'\n'+d.result.outputs.join('\n');
 }
 const reviewPending=(d.artifacts||[]).filter(toSave).length;
 if(d.phase==='review'){
   reviewTitle.hidden=!d.changes?.length;
   text('reviewNote',tr('Review and save · ','Tinjau dan simpan · ')+(d.changes?.length||0)+tr(' source files · ',' file source · ')+reviewPending+tr(' outputs to save',' hasil untuk disimpan'));
   $('apply').disabled=locked||d.runtime?.state==='pending';
   if(reviewPending)$('apply').hidden=false;
   if(!reviewPending&&d.workspace?.auto_saved&&!d.changes?.length){
     $('apply').hidden=false;
     text('reviewNote',tr('Auto-saved. Finish to access rollback for the last batch.','Tersimpan otomatis. Selesaikan untuk membatalkan batch terakhir.'));
   }
   $('apply').textContent=reviewPending?tr('Save changes + '+reviewPending+' outputs','Simpan perubahan + '+reviewPending+' hasil'):d.workspace?.auto_saved&&!d.changes?.length?tr('Finish','Selesai'):tr('Save source changes','Simpan perubahan source');
 }

 draftList.replaceChildren();
 const drafts=(d.recent||[]).filter(r=>r.draft);
 draftList.hidden=d.phase!=='idle'||!drafts.length;
 if(!draftList.hidden){
  for(const r of drafts){const b=document.createElement('button');b.type='button';b.className='wide';b.textContent=r.name;b.onclick=async()=>{if(await act('restore_draft',{draft:r.draft}))gotoSection('session')};draftList.append(b)}
 }
 reconnectButton.hidden=!d.reconnect_available;
 reconnectButton.disabled=locked;
 suspendButton.disabled=locked||d.runtime?.state==='pending';
 suspendPrepared.disabled=locked;
 const h=d.hub;if(!h)return;
 const configured=!!d.device.configured;
 const rt=d.runtime||{};
 runtimeSettings.hidden=d.phase!=='idle';
 const paired=!!rt.native_configured;
 text('linuxGuideTitle',paired?tr('Open Qpeo Runtime','Buka Qpeo Runtime'):tr('Add Linux tools','Tambahkan alat Linux'));
 text('linuxGuideNote',paired?tr('Key saved. Open to start or reconnect Linux.','Kunci tersimpan. Buka untuk menyalakan atau menyambungkan ulang Linux.'):tr('Optional for Blender and desktop tools. Basic Python and JavaScript are built in.','Opsional untuk Blender dan alat desktop. Python dasar dan JavaScript sudah tersedia.'));
 text('cloudSetupTitle',rt.cloud_configured?tr('Manage cloud access','Kelola akses cloud'):tr('Use a cloud server','Gunakan server cloud'));
 $('settingsStart').hidden=!!d.device.configured||d.phase!=='idle';
 for(const id of ['runtimePreparedButton','runtimeActiveButton']){
   const b=$(id),cloud=$(id+'Cloud'),repair=$(id+'Repair');
   b.disabled=locked||!rt.local_available;
   b.textContent=rt.local_enabled?tr('Manage local execution','Kelola eksekusi lokal'):tr('Enable local execution','Aktifkan eksekusi lokal');
   if(rt.native_configured&&!rt.native_enabled&&!rt.cloud_enabled)b.textContent=tr('Review Linux access for this project','Tinjau izin Linux untuk proyek ini');
   b.setAttribute('aria-pressed',String(!!rt.local_enabled));
   if(rt.native_enabled||repair.dataset.workspace!==(d.workspace?.id||'')){repair.hidden=true;repair.previousElementSibling.hidden=true;repair.dataset.workspace=(d.workspace?.id||'')}
   cloud.hidden=!rt.cloud_configured;cloud.textContent=rt.cloud_enabled?tr('Disable cloud runtime','Nonaktifkan runtime cloud'):tr('Use cloud runtime instead','Gunakan runtime cloud');
   const activeCount=rt.active_jobs?.length||0;
   const engines=rt.cloud_enabled?'Cloud':rt.native_enabled?'Python · JS · WebView · Linux':rt.local_enabled?'Python · JS · WebView':tr('Local execution off','Eksekusi lokal mati');
   const linuxHint=rt.native_configured&&!rt.native_enabled&&!rt.cloud_enabled?tr(' · Linux paired, not enabled for this project',' · Linux tertaut, belum diizinkan di proyek ini'):'';
   text(id+'State',engines+linuxHint+(activeCount?' · '+activeCount+tr(' running',' berjalan'):'')+(rt.recoverable_native_job?tr(' · Enable Linux to recover',' · Aktifkan Linux untuk memulihkan'):''));

 }

 $('hubDetails').hidden=!h.ready;
 $('hubChat').hidden=true;
 $('hubConnect').hidden=!configured||(h.ready&&!h.oauth);
 $('hubStatus').hidden=!configured;
 if(h.ready)text('hubStatus',tr('MCP URL is reachable. Pair or enable Qpeo in your AI app before starting.','URL MCP dapat dijangkau. Hubungkan atau aktifkan Qpeo di aplikasi AI sebelum mulai.'));
 if(h.reconnecting)text('hubStatus',h.progress);
 if(configured&&!h.running&&!h.error&&!h.ready)text('hubStatus',tr('Connect to get your MCP URL.','Hubungkan untuk mendapatkan URL MCP.'));
 $('hubConnect').disabled=h.running&&!h.ready;
 if(!configured)accountBox.open=true;
 nativeChat.hidden=h.provider==='custom';setupHint.hidden=configured||!nativeChat.hidden;
 setupHint.textContent=tr('Set up ngrok in AI connection, then return to Current project.','Atur ngrok di Koneksi AI, lalu kembali ke Proyek saat ini.');
 $('start').hidden=!configured;
 $('hubStop').disabled=['connecting','active','stopping'].includes(d.phase);
 const w=d.workspace;
 const select=$('hubProvider'),picker=$('hubProviderPicker');
 select.disabled=['connecting','stopping'].includes(d.phase);
 if(picker){
  const host=!['settings','setup'].includes(sectionName)&&['active','prepared'].includes(d.phase)?(d.phase==='active'?activeProvider:preparedProvider):select.parentElement;
  if(picker.parentElement!==host){if(host===select.parentElement)select.before(picker);else host.append(picker)}
  syncSelectors()
 }
 if(w){
  trust.hidden=w.readonly;trust.disabled=locked;
  trust.textContent=tr('Auto-apply / Trusted workspace','Simpan otomatis / Proyek tepercaya')+' · '+(w.trusted?'ON':'OFF');
  text('workspaceScope',(w.duplicate?tr('Duplicate name. Check folder. ','Nama sama. Periksa folder. '):'')+w.id+' · '+h.label+' · '+w.file_count+' '+tr('selected files','file dipilih')+' · '+(w.readonly?tr('read only','baca saja'):w.trusted?tr('auto-apply enabled','simpan otomatis aktif'):tr('edits staged for review','edit masuk tinjauan')));
  text('accessStatus',h.reconnecting?h.progress:w.access?tr(h.label+' has access to this workspace. Switch AI without losing staged edits.',h.label+' memiliki akses ke proyek ini. Ganti AI tanpa kehilangan edit sementara.'):'');
 }
 text('prepare',mode==='new'?(tr('Create project','Buat proyek')):tr('Review files','Tinjau file'));
 const custom=h.provider==='custom';
 text('openNow',custom?tr('Copy project prompt','Salin prompt proyek'):tr('Continue in ','Lanjut di ')+h.label);
 handoffOptions.hidden=custom||!w?.access;startCopy.hidden=false;
 setupApp.hidden=custom;setupCopy.hidden=!w?.access;
 setupActions.hidden=custom&&!w?.access;
 text('setupApp',tr('Open app · ','Buka aplikasi · ')+h.label);
 text('hubOpen',tr('Connector setup in browser','Atur konektor di browser'));
 $('hubOpen').removeAttribute('target');
 $('openNow').hidden=!w?.access;
 $('openNow').href='qpeo://open-project';
 text('handoffNote',h.provider==='gemini'?tr('Paste into your existing chat to resume work, or start a new chat. Select Qpeo with @ in Gemini.','Tempel ke chat sebelumnya untuk melanjutkan, atau mulai chat baru. Pilih Qpeo dengan @ di Gemini.'):h.provider==='custom'?tr('Paste into your MCP client.','Tempel ke klien MCP.'):tr('Paste into the existing or a new chat and enable the Qpeo connector.','Tempel ke chat sebelumnya atau baru dan aktifkan konektor Qpeo.'));
 text('workHint',tr('Other chats using this connector can also reach this active folder. Return here to stop access and review changes.','Chat lain yang memakai konektor ini juga dapat mengakses folder aktif. Kembali ke sini untuk menghentikan akses dan meninjau perubahan.'));

 if(d.native_chat){
  select.disabled=true;handoffOptions.hidden=true;
  text('accessStatus',tr('Native chat · local','Chat native · lokal'));
  text('workHint',tr('Automatic tools and replies until Stop. Keep this chat visible.','Eksekusi dan balasan otomatis sampai Stop. Biarkan chat ini terlihat.'));
 }
 if(d.phase==='active'&&launchProject&&w?.access&&!document.hidden&&!h.pending?.length){
  const pending=launchProject;launchProject=false;
  if(w.id===launchWorkspace?.id&&h.provider===launchWorkspace.provider&&!['settings','setup'].includes(sectionName)){
   if(!d.prefs.auto||custom){if(secret==='test')copyPrompt.click();else location.href='qpeo://copy-project'}
   else beginProviderLaunch()
  }
 }
 if(['review','complete','idle'].includes(d.phase))launchProject=false;

 if(d.phase==='prepared')text('start',custom||!d.prefs.auto?tr('Start & copy','Mulai & salin'):tr('Start & open ','Mulai & buka ')+h.label);
}
$('prepareForm').onsubmit=async e=>{
 e.preventDefault();if(!current||locked)return;
 const create=mode==='new';
 if(!create&&!$('folder').value){browseExisting();return}
 if(create&&!$('name').value.trim())$('name').value='Project-'+new Date().toISOString().replace(/[-:T]/g,'').slice(2,14);
 const args={mode,scope:current.prefs.scope||64,readonly:!!current.prefs.readOnly};
 if(create)Object.assign(args,{name:$('name').value.trim(),parent:$('parent').value,share:[]});
 else Object.assign(args,{path:$('folder').value,share:$('share').value.split('\n').map(s=>s.trim()).filter(Boolean)});
 if(await act('prepare',args))taskField.value=''
};
async function runProject(dest='app'){
 if(locked||current?.phase!=='prepared')return;
 launchWorkspace={id:current.workspace.id,provider:current.hub.provider};launchProject=dest;
 if(!await act('start',{task:taskField.value}))launchProject=false
}
$('start').onclick=()=>runProject();

"""

CONTROLS=r"""
const iconPaths={
  folder:'M3 6a2 2 0 0 1 2-2h5l2 3h8a1 1 0 0 1 1 1v10a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z',
  help:'M3 12a9 9 0 1 0 18 0 9 9 0 1 0-18 0M9 9a3 3 0 1 1 4 3q-1 0-1 2M12 17h.01',
  sky:'M6 17a4 4 0 0 1 .6-8 5.5 5.5 0 0 1 10.7-1.1A4.6 4.6 0 1 1 18 17H6 M9 13l3-3 3 3M12 10v10',
  plane:'M3 9 21 3l-6 18-4-8-8-4ZM11 13 21 3',
  phone:'M8 2h8q2 0 2 2v16q0 2-2 2H8q-2 0-2-2V4q0-2 2-2ZM11 18h2',
  key:'M14 14a6 6 0 1 0-4-4l-7 7v4h4v-3h3v-2l4-2ZM16 7v.2',
  close:'M12 3v8M7 6a9 9 0 1 0 10 0',
  confirm:'M4 12l5 5L20 6',
  lang:'M3 12h18M12 3a9 9 0 1 0 .001 0ZM12 3q-8 9 0 18 8-9 0-18Z'
};
function glyph(kind){
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
 svg.setAttribute('aria-hidden','true');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('class','sieveIcon');
 path.setAttribute('d',iconPaths[kind]);svg.append(path);return svg
}
const [accountTitle,deviceTitle]=settings.querySelectorAll('h2');
const accountBox=document.createElement('details'),accountLabel=document.createElement('summary');
accountBox.id='accountBox';accountLabel.textContent=accountTitle.textContent;
accountBox.append(accountLabel,$('accountState'),$('accountState').nextElementSibling,$('login').parentElement);
accountTitle.remove();hub.firstElementChild.append(accountBox);
accountLabel.prepend(glyph('sky'));deviceTitle.prepend(glyph('phone'));
$('login').prepend(glyph('plane'));$('token').prepend(glyph('key'));

function settingRow(el,kind,title,note){
 el.className='action prefLink';const block=document.createElement('span'),name=document.createElement('strong'),hint=document.createElement('small');
 name.id=el.id+'Title';hint.id=el.id+'Note';name.textContent=title;hint.textContent=note;
 block.append(name,hint);el.replaceChildren(glyph(kind),block);
}
const startHelp=document.createElement('button');startHelp.id='settingsStart';startHelp.type='button';
settingRow(startHelp,'plane',tr('Connect your AI first','Hubungkan AI dulu'),tr('Choose your AI app, then follow the connection steps. You can skip Linux.','Pilih aplikasi AI dan ikuti petunjuknya. Linux boleh dilewati.'));
startHelp.onclick=()=>{gotoSection('setup');accountBox.open=true};
settings.querySelector('summary').after(startHelp);
settingRow(managedConfig,'phone','','');
settingRow(nativeConfig,'key',tr('Pair with a Termux key','Hubungkan lewat kunci Termux'),tr('Only for a Linux setup you started yourself. Skip if using Qpeo Runtime.','Khusus Linux yang kamu jalankan sendiri di Termux. Lewati jika pakai Qpeo Runtime.'));
settingRow(runtimeConfig,'sky','',tr('For your own server. Uploads use the internet and may cost money.','Untuk server milikmu. Unggahan memakai internet dan bisa berbayar.'));
settingRow(manageButton,'folder',tr('Manage projects','Kelola proyek'),tr('Remove folders or restore deleted projects.','Hapus folder atau pulihkan proyek terhapus.'));
settingRow(settingsDiagnostic,'help',tr('Copy troubleshooting info','Salin info untuk bantuan'),tr('Copy app status without keys or file paths.','Salin status aplikasi tanpa kunci atau lokasi file.'));
const devicePanel=document.createElement('details'),deviceLabel=document.createElement('summary');
devicePanel.id='devicePanel';deviceLabel.textContent=tr('Phone details','Detail HP');
devicePanel.append(deviceLabel,$('deviceInfo'));deviceTitle.replaceWith(devicePanel);
devicePanel.nextElementSibling?.remove();
const toolsHeading=document.createElement('h2');toolsHeading.textContent=tr('Tools on this phone','Alat di HP ini');
runtimeSettings.prepend(toolsHeading);
$('savePrefs').after(runtimeSettings,manageButton,settingsDiagnostic,devicePanel);
const scopeText=settings.querySelector('label[for=scope]');
scopeText.textContent=tr('Space for selected files (MiB)','Ruang untuk file pilihan (MiB)');
const sizeTip=document.createElement('p');sizeTip.textContent=tr('Keep the default unless your selected files are too large.','Biarkan seperti ini kecuali file pilihanmu terlalu besar.');
$('scope').after(sizeTip);
const soundLabel=document.createElement('label'),soundPref=document.createElement('input');
soundLabel.className='check';soundPref.type='checkbox';soundPref.id='studioSound';soundPref.checked=false;
soundLabel.append(soundPref,tr('Voice & sound effects','Suara & efek bunyi'));
$('auto').closest('label').before(soundLabel);
let soundChanged=false,soundEntered=false;
try{soundPref.checked=localStorage.getItem('sound')!=='off'}catch{}
const quickSound=document.createElement('button');quickSound.id='quickSound';quickSound.type='button';
quickSound.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M3 9v6h4l5 4V5L7 9z"/><path class="wave" d="M16 9a5 5 0 0 1 0 6M19 6a9 9 0 0 1 0 12"/><path class="off" d="m16 10 5 5m0-5-5 5"/></svg>';
$('pageName').after(quickSound);
quickSound.onclick=()=>changeSound(soundPref.checked);
function soundState(muted){
 soundPref.checked=!muted;
 quickSound.setAttribute('aria-pressed',String(muted));
 quickSound.setAttribute('aria-label',muted?tr('Enable sound','Aktifkan suara'):tr('Mute sound','Matikan suara'));
 quickSound.title=quickSound.getAttribute('aria-label');
 try{localStorage.setItem('sound',muted?'off':'on')}catch{}
}
function changeSound(muted){
 soundChanged=true;soundState(muted);postScene({cmd:'mute',muted});
 if(secret!=='test')location.href=muted?'qpeo://sound-off':'qpeo://sound-on';
}
soundPref.onchange=()=>changeSound(!soundPref.checked);
soundState(!soundPref.checked);
function cueUI(tone){if(soundPref.checked)postScene({cmd:'sound',tone})}
document.addEventListener('click',e=>{
 const b=e.target.closest('button,summary,a.action,input[type=checkbox]');
 if(!b||b.disabled||b===soundPref||b===quickSound)return;
 const tone=b.matches('input')?(b.checked?'on':'off'):b.matches('#savePrefs,.dialogPrimary,#apply,#start,#prepare')?'save':
 b.matches('#studioHome,.dialogCancel,.dialogActions button:first-child')?'back':
 b.matches('summary,.paperSelect,#exit')?'open':'tap';
 cueUI(tone)
},true);
window.syncStudioSound=(muted=!soundPref.checked)=>{
 if(!soundEntered&&!soundChanged)soundState(muted);
 soundEntered=true;postScene({cmd:'mute',muted:!soundPref.checked})
};
window.enterStudio=(muted=!soundPref.checked)=>{window.syncStudioSound(muted);postScene({cmd:'enter'})};

const veilDialog=document.createElement('dialog');
veilDialog.id='qpeoDialog';veilDialog.hidden=true;
veilDialog.innerHTML='<div class="dialogShade"></div><section role="dialog" aria-modal="true" aria-labelledby="dialogHeading" class="dialogPaper"><div class="dialogGrip"></div><h2 id="dialogHeading"></h2><div id="dialogContent"></div></section>';
document.body.append(veilDialog);
let dialogResolve=null,dialogFocus=null;
function closeDialog(result=false){
 if(veilDialog.hidden)return false;
 if(veilDialog.open)veilDialog.close();
 veilDialog.hidden=true;
 page.inert=inMenu;
 const resolve=dialogResolve;dialogResolve=null;
 dialogFocus?.focus({preventScroll:true});dialogFocus=null;
 resolve?.(result);return true
}
veilDialog.querySelector('.dialogShade').onclick=()=>closeDialog();
veilDialog.addEventListener('cancel',e=>{e.preventDefault();closeDialog()});
function openDialog(title,icon='plane'){
 if(!veilDialog.hidden)closeDialog();
 dialogFocus=document.activeElement;
 $('dialogHeading').textContent=title;$('dialogContent').replaceChildren();
 $('dialogHeading').prepend(glyph(icon));veilDialog.hidden=false;
 if(typeof veilDialog.showModal==='function')veilDialog.showModal();
 page.inert=true
}
function dialogButton(label,fn,style=''){
 const b=document.createElement('button');b.type='button';b.textContent=label;b.className=style;b.onclick=fn;return b
}
function qpeoConfirm(copy){
 const exit=document.activeElement===$('exit')||/^(Close Qpeo|Tutup Qpeo)/.test(copy);
 openDialog(exit?tr('Close Qpeo?','Tutup Qpeo?'):tr('Confirm action','Konfirmasi tindakan'),exit?'close':'confirm');
 if(exit)copy=tr('Staged work is kept as a local draft; the connection and runtime jobs stop.','Pekerjaan sementara disimpan sebagai draf lokal; koneksi dan pekerjaan runtime berhenti.');
 const p=document.createElement('p');p.textContent=copy;
 const row=document.createElement('div');row.className='dialogActions';
 row.append(dialogButton(tr('Cancel','Batal'),()=>closeDialog()),dialogButton(exit?tr('Close Qpeo','Tutup Qpeo'):tr('Continue','Lanjutkan'),()=>closeDialog(true),'dialogPrimary'));
 $('dialogContent').append(p,row);row.firstChild.focus();
 return new Promise(resolve=>dialogResolve=resolve)
}
async function manageProjects(selected=null,picker=null){
 if(!current||locked||!await ensureSwitchable())return;
 if(selected)selected=(current.recent||[]).find(r=>r.path===selected.path)||selected;
 const rows=selected?[selected]:(current.recent||[]);
 openDialog(selected?selected.name:tr('Manage projects','Kelola proyek'),'confirm');
 const content=$('dialogContent');
 if(!rows.length){const empty=document.createElement('p');empty.textContent=tr('No projects to manage.','Tidak ada proyek untuk dikelola.');content.append(empty)}
 for(const r of rows){
  const group=document.createElement('div');group.className='runtimeControls';
  const title=document.createElement('p');title.textContent=r.name;group.append(title);
  if(r.draft||r.recovery){
   const warning=document.createElement('p');warning.textContent=tr('Finish the saved draft or interrupted save first.','Selesaikan draf atau penyimpanan tertunda dahulu.');group.append(warning)
  }else{
   async function remove(mode){
    closeDialog();
    const copy=mode==='unlink'?tr('Remove this project from Qpeo? Original phone files will remain.','Lepas proyek dari Qpeo? File asli di HP tetap ada.'):tr('Delete this folder and all files? A recovery copy will stay in Qpeo until erased.','Hapus folder dan semua file? Salinan pemulihan tetap di Qpeo sampai dihapus.');
    if(!await qpeoConfirm(r.name+' — '+copy)){await manageProjects(selected,picker);return}
    const ok=await act('delete_project',{path:r.path,mode,confirm:true,...(picker?{picker_parent:picker.path,picker_offset:picker.offset}: {})});
    if(ok){
     if($('folder').value===r.path)resetFolder();
     sendMenu(false);
     if(picker&&pickerMode)await browse(picker.path)
    }
    if(inMenu)postScene({cmd:'notice',text:ok?tr('Project removed','Proyek dihapus'):$('error').textContent})

   }
   if(r.linked)group.append(dialogButton(tr('Remove from Qpeo (keep files)','Lepas dari Qpeo (simpan file)'),()=>remove('unlink'),'dialogOption'));
   group.append(dialogButton(r.linked?tr('Delete phone folder & files','Hapus folder HP & file'):tr('Delete project & files','Hapus proyek & file'),()=>remove('delete'),'dialogOption'));
  }
  content.append(group)
 }
 if(!selected)for(const item of current.trash||[]){
  const group=document.createElement('div');group.className='runtimeControls';
  const title=document.createElement('p');title.textContent=tr('Deleted · ','Dihapus · ')+item.name;group.append(title);
  for(const [action,label] of [['trash_restore',tr('Restore to Qpeo Projects','Pulihkan ke Projects Qpeo')],['trash_purge',tr('Erase copy permanently','Hapus salinan permanen')]]){
   group.append(dialogButton(label,async()=>{
    closeDialog();
    if(await qpeoConfirm(item.name+' — '+label+'?')){
     if(!await act(action,{id:item.id,confirm:true}))return;
     sendMenu(false)
    }
    await manageProjects()
   },'dialogOption'))
  }
  content.append(group)
 }
 content.append(dialogButton(tr('Close','Tutup'),()=>closeDialog(),'dialogCancel'))
}
function bindProjectHold(b,row,picker=null){
 let press=null,timer=0,consumed=false;
 function cancel(){clearTimeout(timer);timer=0;press=null}
 function show(){
  if(locked||b.disabled||!b.isConnected||current?.phase!=='idle')return;
  consumed=true;cancel();releasePreview();
  const known=(current.recent||[]).find(r=>r.path===row.path)||row;
  manageProjects(known,picker)
 }
 b.addEventListener('pointerdown',e=>{
  if(!e.isPrimary||e.button!==0)return;
  consumed=false;cancel();press={id:e.pointerId,x:e.clientX,y:e.clientY};
  timer=setTimeout(()=>{if(press)show()},520)
 });
 b.addEventListener('pointermove',e=>{if(press?.id===e.pointerId&&Math.hypot(e.clientX-press.x,e.clientY-press.y)>10)cancel()});
 for(const ev of ['pointerup','pointercancel','lostpointercapture','pointerleave'])b.addEventListener(ev,cancel);
 b.addEventListener('contextmenu',e=>{e.preventDefault();if(!consumed)show()});
 b.addEventListener('keydown',e=>{if(e.key==='ContextMenu'||(e.shiftKey&&e.key==='F10')){e.preventDefault();show()}});
 b.addEventListener('click',e=>{if(consumed){consumed=false;e.preventDefault();e.stopImmediatePropagation()}},true)
}
const selectors=[];
for(const id of ['hubProvider','lang']){
 const select=$(id);if(!select)continue;
 const b=dialogButton('',()=>{
  if(select.disabled||locked)return;
  openDialog(select.getAttribute('aria-label')||tr('Language','Bahasa'),id==='lang'?'lang':'plane');
  for(const option of select.options){
   const choice=dialogButton(option.textContent,()=>{
     closeDialog();
     if(select.value!==option.value){select.value=option.value;syncSelectors();select.dispatchEvent(new Event('change',{bubbles:true}))}
   },'dialogOption');
   choice.setAttribute('aria-pressed',String(option.selected));$('dialogContent').append(choice)
  }
  $('dialogContent').append(dialogButton(tr('Cancel','Batal'),()=>closeDialog(),'dialogCancel'));
  $('dialogContent').querySelector('[aria-pressed=true]')?.focus()
 },'paperSelect');
 b.setAttribute('aria-haspopup','dialog');b.id=id+'Picker';select.hidden=true;select.before(b);selectors.push([select,b])
}
function syncSelectors(){for(const [s,b] of selectors){b.textContent=s.selectedOptions[0]?.textContent||'';b.disabled=s.disabled||locked}}
const activeProvider=document.createElement('div'),preparedProvider=document.createElement('div');
for(const [host,anchor] of [[activeProvider,$('openNow')],[preparedProvider,taskLabel]]){
 host.className='providerChoice';const label=document.createElement('span');
 label.textContent=tr('AI provider','Penyedia AI');host.append(label);anchor.before(host)
}
$('hubProvider').onchange=async()=>{
 const p=$('hubProvider').value,old=current.hub.provider;
 if(p===old)return;
 if(current.phase==='active'&&!await qpeoConfirm(tr('Transfer this workspace to the selected AI? The previous AI loses access. Your staged files, task and enabled local runtime stay here. Cloud upload permission resets.','Alihkan proyek ke AI pilihan? AI sebelumnya kehilangan akses. File sementara, tugas dan runtime lokal tetap di sini. Izin unggah cloud direset.'))){
  $('hubProvider').value=old;syncSelectors();return
 }
 await act('hub_select',{provider:p,confirm:true});
 $('hubProvider').value=current.hub.provider;syncSelectors()
};
syncSelectors();
const originalBusy=busy;
busy=function(value){originalBusy(value);quickSound.disabled=false;if(!value&&current)drawHome(current);syncSelectors()};
const prevRender=render;
render=function(d){prevRender(d);syncSelectors()};
// Touch implicitly captures its first target. Hit-test the finger, not the captured node.
// Sliding previews another action but cannot confirm, change provider, or start a job.
let over=null,gesture=null,suppressUntil=0;
function controlAt(n){
 const b=n?.closest?.('button,summary,.check,a.action');
 return b&&!b.disabled&&!b.closest('[inert]')&&!b.querySelector('input:disabled')?b:null
}
function preview(b){
 if(over===b)return;
 over?.classList.remove('tracking');over=b;
 if(b){b.classList.add('tracking');cueUI('hover')}
}
function releasePreview(){gesture=null;preview(null)}
document.addEventListener('pointerover',e=>{
 if(e.pointerType!=='touch'&&!gesture)preview(controlAt(e.target))
},true);
document.addEventListener('pointerout',e=>{
 if(e.pointerType!=='touch'&&!gesture)preview(controlAt(e.relatedTarget))
},true);
document.addEventListener('pointerdown',e=>{
 if(!e.isPrimary||e.button!==0)return;
 suppressUntil=0;
 const b=controlAt(e.target);
 gesture={id:e.pointerId,b,left:false};preview(b)
},true);
document.addEventListener('pointermove',e=>{
 if(gesture?.id!==e.pointerId)return;
 const b=controlAt(document.elementFromPoint(e.clientX,e.clientY));
 if(b!==gesture.b)gesture.left=true;
 preview(b)
},{passive:true,capture:true});
for(const name of ['pointerup','pointercancel'])document.addEventListener(name,e=>{
 if(gesture?.id!==e.pointerId)return;
 if(gesture.b&&(gesture.left||name==='pointercancel'||gesture.b!==controlAt(document.elementFromPoint(e.clientX,e.clientY))))suppressUntil=performance.now()+450;
 releasePreview()
},true);
window.addEventListener('click',e=>{
 if(e.detail&&performance.now()<suppressUntil){e.preventDefault();e.stopImmediatePropagation()}
},true);
window.addEventListener('blur',releasePreview);
document.addEventListener('visibilitychange',releasePreview);
const originalBack=window.qpeoBack;
window.qpeoBack=()=>closeDialog()||cancelProviderLaunch()||originalBack();
document.addEventListener('keydown',e=>{
 if(veilDialog.hidden)return;
 if(e.key==='Escape'){e.preventDefault();closeDialog()}
 if(e.key==='Tab'){
  const all=[...veilDialog.querySelectorAll('button:not(:disabled)')],i=all.indexOf(document.activeElement);
  if(e.shiftKey&&i<=0){e.preventDefault();all.at(-1)?.focus()}
  else if(!e.shiftKey&&(i<0||i===all.length-1)){e.preventDefault();all[0]?.focus()}
 }
});

"""

def home(s,language):
    en=language=='en'
    s=s.replace('Tutup Qpeo? Perubahan yang belum disimpan dibuang.','Close Qpeo? Staged work is retained as a local draft; running jobs stop.').replace('Close Qpeo? Unsaved changes will be discarded.','Close Qpeo? Staged work is retained as a local draft; running jobs stop.')
    s=s.replace("if(locked)return;try{render(await api('status'))}catch(e){message(e.message);if(pollTimer){clearInterval(pollTimer);pollTimer=null}}", "if(locked)return;const before=current;try{const next=await api('status');if(!locked&&current===before)render(next)}catch(e){if(!locked)message(e.message)}")
    s=s.replace("document.querySelectorAll('button')","document.querySelectorAll('main button')")
    s=s.replace('</style>',STYLE+'</style>').replace('#162b37','#f8f5eb')
    s=s.replace('<details id="settings"','<details hidden id="settings"')

    s=s.replace('<section id="active" hidden>', '<section id="active" hidden><a class="action wide" id="openNow" hidden></a>')
    s=s.replace('id="calls" class="metric">0 panggilan</div><p>', 'id="calls" class="metric">0 panggilan</div><p id="workHint">')
    s=s.replace('id="calls" class="metric">0 calls</div><p>', 'id="calls" class="metric">0 calls</div><p id="workHint">')
    s=s.replace('placeholder="Example: night-market"','placeholder="Optional · auto-name"').replace('placeholder="contoh: ruang-bermain"','placeholder="Opsional · nama otomatis"')
    s=s.replace('drawSettings(d);','drawSettings(d);drawHome(d);')
    s=s.replace("if(!secret)message",JS.replace('FONTDATA',json.dumps(font))+"\nif(!secret)message")
    s=s.replace('<div class="wordmark">Qpeo<span>.</span></div>','<button class="wordmark" id="studioHome" aria-label="Back"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M20 12H4m7-7-7 7 7 7"/></svg></button><strong id="pageName"></strong>')
    s=s.replace("const h=d.hub;if(!h)return;","const h=d.hub;if(!h)return;paintPage(d);")
    s=s.replace("pickerData=d;$('idle').hidden=true;", "pickerData=d;paintPage(current);$('idle').hidden=true;")
    s=s.replace("if(!secret)message",STUDIO+"\nif(!secret)message")
    s=re.sub(r"\.onclick=\(\)=>\{if\(confirm\(", ".onclick=async()=>{if(await qpeoConfirm(",s)
    s=s.replace("if(!confirm(","if(!await qpeoConfirm(")
    s=s.replace("if(!secret)message",CONTROLS+"\nif(secret)loadStudio();"+"\nif(!secret)message")
    # Each root has a single destination. Android storage only supports open, never create.
    s=s.replace('for(const item of d.roots){', '''manual.open=false;$('manualPath').value='';
    for(const item of d.roots){
      if(!item.permission_needed||pickerMode==='new')continue;
      item.name=tr('Browse Android storage','Buka penyimpanan Android');''')
    s=s.replace("b.onclick=()=>browse(item.path);$('pickerItems').append(b)", "b.onclick=()=>browse(item.path);if(pickerMode==='existing')bindProjectHold(b,item,{path:d.path,offset});$('pickerItems').append(b)")
    s=s.replace("b.onclick=()=>{setSelected('existing',f.path,f.name)};$('recent').append(b)", "b.onclick=()=>{setSelected('existing',f.path,f.name)};bindProjectHold(b,f);$('recent').append(b)")
    s=s.replace('for="lang"','for="langPicker"')
    from qpeo_version import ANDROID_VERSION
    return s.replace('Qpeo __VERSION__','Qpeo '+ANDROID_VERSION)

STYLE += r"""
.runtimeControls{display:grid;gap:12px;padding-block:8px!important}
.runtimeControls p{margin:0;overflow-wrap:anywhere}
.runtimeControls button,.runtimeControls a{margin:0;min-height:48px;white-space:normal}
#hubPending .panel{padding:14px!important;border-radius:14px;margin:12px 0!important;display:flex;gap:12px;flex-wrap:wrap}
#hubPending .panel p{flex:0 0 100%;margin:0;line-height:1.4;overflow-wrap:anywhere}
#hubPending .panel button{flex:1;min-height:48px;margin:0}
main{scroll-padding-bottom:24px;padding-bottom:max(24px,env(safe-area-inset-bottom))!important}
button:disabled{opacity:.48;cursor:not-allowed;box-shadow:none!important}
"""

STYLE += r"""
/* Large text wraps and small screens retain full-width touch targets. */
main button,main a.action{min-height:48px;white-space:normal;overflow-wrap:anywhere}
main .row{flex-wrap:wrap;gap:10px}
main .row>button,main .row>a.action{min-width:0}
main #error{overflow-wrap:anywhere;white-space:pre-wrap}
main #hubPending .panel button{min-width:100px}
@media(max-width:360px){main .copyrow{flex-wrap:wrap;gap:10px}main .copyrow input{min-width:0;flex:1 1 100%}main .copyrow button{flex:1}main[data-screen=setup],main[data-screen=settings]{top:23%}}
"""

STYLE += r"""
/* Uniform separation between stacked actions; flex/grid groups own their internal gaps. */
main .row,main .copyrow,main .choices,.dialogActions{gap:12px}
main :is(section,form,details,.panel,#completeBody):not(.runtimeControls) > :is(button,a.action,.row,.choices,.copyrow,.runtimeControls) + :is(button,a.action,.row,.choices,.copyrow,.runtimeControls){margin-block-start:12px}
main #hubPending .panel button{margin:0!important}
main #prepared > .row + button,main #review > .row + button,main #active > .row + button{margin-block-start:14px}
main #pickerItems button,main #recent button{margin-block:0}
#quickSound{flex:none;width:44px;height:44px;min-height:44px;padding:0;border-radius:50%;border:1px solid #b9c4b9;background:#fffdf6;color:var(--ink)}
#quickSound svg{width:21px;height:21px}
#quickSound[aria-pressed=true] .wave,#quickSound[aria-pressed=false] .off{display:none}
#pageName{min-width:0;overflow-wrap:normal}
#studioHome{min-height:44px;width:44px;height:44px}
main #quickSound{border-radius:50%}
.dialogPaper .runtimeControls{border-bottom:1px dashed var(--edge);margin-bottom:12px}
"""

STYLE += r"""
/* A visible control reserves space before the next group, even across sections,
   hidden siblings, dynamically inserted alerts, or expanded details. */
:root{--action-space:14px}
main > :is(button,a.action,.row,.runtimeControls,.providerChoice):not([hidden]){margin-block-end:var(--action-space)!important}
main :is(section,form,.panel,details,#hubDetails,#newFields,#existingFields,#manualCredentials,#completeBody,#activeArtifacts,#reviewArtifacts,#changes,#pickerRoots) > :is(button,a.action,summary,.check,.row,.copyrow,.choices,.runtimeControls,.providerChoice,details,input,textarea,select):not([hidden]){margin-block-end:var(--action-space)!important}
main :is(.row,.copyrow,.choices,.runtimeControls,.providerChoice) > :is(button,a.action,input,select){margin-block:0!important}
main :is(#pickerItems,#recent,#changes) > button{margin-block:0!important}
main .runtimeControls{gap:var(--action-space);padding-block:0!important}
main .row,main .copyrow,main .choices,.dialogActions{gap:var(--action-space)}
main #hubPending .panel{gap:var(--action-space)}
main #hubPending .panel button{margin:0!important}
main #settings .check,main #prepareForm .check{margin-block-end:var(--action-space)!important}
main #copyDiagnostics{margin-block-end:18px!important}
#hubOpen,#setupApp,#setupCopyPrompt,#copyPrompt,#openWeb{min-height:48px}
#setupApp,#setupCopyPrompt,#copyPrompt,#openWeb{background:#fffdf6;color:var(--sea);border:1px solid #b6c7b9}
"""

STYLE += r"""
.dialogPaper .dialogOption{margin-block-end:12px}
.dialogPaper .dialogCancel{margin-block-start:12px}
.dialogPaper .runtimeControls{gap:14px}
"""

STYLE += r"""
/* Keep scrolled/focused controls clear of the sticky sheet header. */
main{scroll-padding-block-start:88px}
main :is(button,a.action,summary,input,textarea,select,label.check){scroll-margin-block:6px}
"""

STYLE += r"""
main[data-screen=review]{inset:3% 3.4% 2%;max-width:850px;margin-inline:auto}
#review #reviewPath{font-weight:750;font-size:17px;color:var(--ink);overflow-wrap:anywhere}
#review #reviewNote{font-size:14px;background:#e6f1e9;padding:12px;border-radius:12px;color:#12585d}
#reviewFilesTitle{font-size:17px;margin:16px 0 6px}
#review #changes{border:1px solid #b6c7b9;border-radius:12px;padding:6px 12px;background:#fffdf6}
#review #changes:empty{display:none}
#review #changes .change{gap:12px;min-height:52px;text-align:left;font-size:14px}
#review #changes .change span{min-width:0;overflow-wrap:anywhere}
#review #changes .change em{flex:none;font-size:12px;background:#e6f1e9;color:#12585d;padding:4px 8px;border-radius:6px}
#review #diffBox{background:#fffdf6;border:1px solid #b6c7b9;border-radius:12px;scroll-margin-top:80px}
#review #diff{font:12px/1.65 monospace;max-height:48vh;overflow:auto;white-space:pre;color:#1b3036;padding:6px 0}
#diff span{display:block;padding-inline:8px;min-height:1.65em;white-space:pre}
#diff .diffAdded{background:#d8efdd;color:#154d29}
#diff .diffRemoved{background:#fbe4df;color:#842f24}
#diff .diffHeader{background:#e4edf1;color:#31566b}
.workflowRequest{background:#fff1cf;border:1px solid #b8873c;border-radius:12px;padding:13px;margin:14px 0;color:#53401d}
.workflowRequest p{margin:6px 0 12px;font-size:14px}.workflowRequest button{margin-bottom:0!important}
"""

STYLE += r"""
main[data-screen=prepared]{top:9%}
main #startRow{display:grid;grid-template-columns:minmax(72px,1fr) minmax(125px,2fr);margin-top:12px}
main #startRow button{padding-inline:8px}
main #handoffOptions summary{color:#12585d;font-weight:750;min-height:44px;padding:12px 0}
main .runtimeControls button[aria-pressed=true]{background:#d6f4e8;color:#105553;border-color:#88c6ad}
main .runtimeFailure{color:#9a3928;font-size:14px}
main #startCopy{margin-top:2px}
"""

STYLE += r"""
.dialogPaper .runtimeControls a.action{display:flex;align-items:center;justify-content:center;color:#12585d;background:#e6f1e9;border-radius:12px;text-decoration:none;padding:10px}
.dialogPaper .runtimeControls .dialogOption{margin:0}
"""

STYLE += r'''
#settings .prefLink:not([hidden]){display:grid!important;grid-template-columns:36px minmax(0,1fr) 10px;align-items:center;gap:12px;width:100%;height:auto;white-space:normal;text-align:left;padding:15px 13px;margin:0 0 14px!important;background:#fffef9;border:1px solid #e4d9bf;border-radius:19px;color:#12394c;box-shadow:0 3px 0 #e5d4ad72;text-transform:none;letter-spacing:0;line-height:1.32}
#settings .prefLink:after{content:"";width:7px;height:7px;border:solid #197270;border-width:2px 2px 0 0;transform:rotate(45deg)}
#settings .prefLink .sieveIcon{width:36px;height:36px;padding:8px;border-radius:13px;background:#d6f4e8;color:#086660;box-sizing:border-box}
#settings .prefLink strong,#settings .prefLink small{display:block;overflow-wrap:anywhere;font-size:16px;font-weight:800}
#settings .prefLink small{font-size:13px;font-weight:500;color:#4b605e;line-height:1.45;margin-top:4px}
#settings :is(#settingsStart,#linuxGuide){background:#dbf5eb;border-color:#a5d6c5}
#settings :is(#settingsStart,#linuxGuide) .sieveIcon{background:#ffcd61;color:#12394c}
#settings #workOptions h2{margin:22px 0 12px}
#settings :is(#extraTools,#devicePanel)>summary{padding:13px 4px;min-height:46px;color:#116560;font-weight:750;font-size:15px}
#settings #scope{margin-bottom:4px}
#settings #scope+p{margin:4px 0 16px;color:#58645b;font-size:13px}
#settings #deviceInfo{background:#f6eed8;padding:14px;border-radius:16px;font-size:14px}
'''

STYLE += r'''
#settings #extraTools:not([open])>.prefLink,#settings #workOptions[hidden],#settings #settingsStart[hidden],#settings #devicePanel:not([open])>#deviceInfo{display:none!important}
'''
