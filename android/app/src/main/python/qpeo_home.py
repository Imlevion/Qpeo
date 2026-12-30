"""Touch-first Android home. Assets embedded locally from the owner's Sieve design."""
from qpeo_font import DATA as font
import json
import re

STUDIO=r"""
let studioFrame=null,studioRows=[],inMenu=true,sceneReady=false,sectionName='new',lastPhase='',pushedApproval=false;
const page=document.querySelector('main');
const phaseNames={new:['New project','Proyek baru'],folder:['Open folder','Buka folder'],settings:['Settings','Pengaturan'],setup:['AI connection','Koneksi AI'],prepared:['Project access','Akses proyek'],active:['In progress','Sedang aktif'],connecting:['Connecting','Menghubungkan'],review:['Review edits','Tinjau edit'],complete:['Finished','Selesai'],stopping:['Finishing','Menyelesaikan'],picker:['Choose folder','Pilih folder']};
const postScene=data=>studioFrame?.contentWindow?.postMessage(data,'*');
function sendMenu(menu){
 if(!current||!sceneReady)return;
 studioRows=(current.recent||[]).slice(0,6);
 const resume=current.phase==='idle'?'':tr(...(phaseNames[current.phase]||phaseNames.active));
 postScene({home:true,menu,id:!en,provider:current.hub.label,names:studioRows.map(f=>f.name),resume})
}
function togglePage(show){
 inMenu=!show;
 document.body.classList.toggle('inStudio',inMenu);
 page.inert=inMenu;
 if(studioFrame)studioFrame.inert=show;
 if(show)postScene({cmd:'sheet'});
 page.scrollTop=0;
}
function studio(){
 if(!sceneReady)return;
 if(pickerMode)closePicker();
 settings.open=false;settings.hidden=true;expanded=false;
 document.activeElement?.blur();
 togglePage(false);sendMenu(true);
}
function gotoSection(name){
 sectionName=name;expanded=name==='setup';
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
 if(state==='new'||state==='folder')$('hubProvider').disabled=false;
 if(d.hub?.pending?.length&&!pushedApproval){
  pushedApproval=true;gotoSection('setup')
 }else if(!d.hub?.pending?.length)pushedApproval=false;
 if(sceneReady&&!page.dataset.ready){
  page.dataset.ready='1';sendMenu(d.phase!=='idle');
  if(d.phase!=='idle'||d.hub?.pending?.length)togglePage(true)
 }
 if(!inMenu&&d.phase==='idle'&&!pickerMode&&state==='folder')text('prepare',tr('Review files','Tinjau file'));
}
function loadStudio(){
 const frame=document.createElement('iframe');
 studioFrame=frame;frame.id='studio';frame.title='Qpeo';frame.setAttribute('sandbox','allow-scripts');
 frame.allow='autoplay';frame.referrerPolicy='no-referrer';frame.src='/studio.html';
 document.body.classList.add('inStudio');page.inert=true;document.body.append(frame);
 setTimeout(()=>{if(!sceneReady){frame.remove();studioFrame=null;togglePage(true);document.body.classList.add('offlineScene');if(window.location.hash!=='#test')location.href='qpeo://scene-ready'}},9000)
}
window.qpeoBack=()=>{
 if(inMenu){postScene({cmd:'back'});return true}
 if(pickerMode){closePicker();return true}
 if(!sceneReady)return false;
 studio();return true
};
window.addEventListener('message',e=>{
 if(!studioFrame||e.source!==studioFrame.contentWindow||e.origin!=='null'||e.data?.qpeo!==true)return;
 const {action,index}=e.data;
 if(action==='ready'){sceneReady=true;if(window.location.hash!=='#test')location.href='qpeo://scene-ready';if(current)paintPage(current);return}
 if(action==='minimize'&&inMenu){location.href='qpeo://minimize';return}
 if(!current||!inMenu||!['resume','new','folder','setup','settings','recent','quick'].includes(action))return;
 if(action==='settings'||action==='setup'){gotoSection(action);return}
 if(current.phase!=='idle'){gotoSection('session');return}
 if(action==='folder'||action==='recent'){
  choose('existing');gotoSection('folder');
  const f=action==='recent'&&Number.isInteger(index)&&studioRows[index];
  if(f){setSelected('existing',f.path,f.name);$('prepareForm').requestSubmit()}
  return
 }
 choose('new');gotoSection('new');
 if(action==='quick'){$('name').value='';$('share').value='';$('prepareForm').requestSubmit()}
});
$('studioHome').onclick=studio;
gear.onclick=()=>sectionName==='settings'?studio():gotoSection('settings');
$('newMode').onclick=()=>{choose('new');gotoSection('new')};
$('existingMode').onclick=()=>{choose('existing');gotoSection('folder')};
$('openSetup').onclick=()=>gotoSection('setup');
$('next').onclick=async()=>{if(await act('reset')){$('name').value='';$('share').value='';choose('new');studio()}};
$('back').onclick=async()=>{if(await act('discard'))studio()};
settings.addEventListener('toggle',()=>{if(!settings.open&&sectionName==='settings'&&!inMenu)studio()});
if(secret)loadStudio();
"""
STYLE="""
:root{color-scheme:light;--base:#f8f5eb;--surface:#fffdf7;--line:#24211d33;--text:#1b1a1c;--ink:#1b1a1c;--muted:#605e56;--mint:#235d53;--amber:#993817}
body{background:radial-gradient(#42320a16 .85px,transparent 1px) center top/20px 20px,radial-gradient(ellipse at top,#fffdf6,#f5f1e6);min-height:100vh;font:520 15px/1.45 DM,system-ui,sans-serif}
main{max-width:580px;padding:16px 6vw 32px;padding-inline:min(6vw,30px)}
header{border:0;padding:0;margin:0 0 16px}.wordmark{font-size:36px;font-weight:900;letter-spacing:-2.6px}.wordmark span{color:#ef870f}
.status{margin-left:auto;font-size:12px;color:#34332f}.dot{background:#30957a}
#gear{border-radius:50%;width:42px;min-height:42px;padding:0;background:#ffffffa8}
#gear svg{width:21px;height:21px}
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
#studioHome,#gear{border-radius:50%;height:40px;min-height:40px;width:40px;padding:0;background:#ffca43;color:#231b24;flex:none;border:0}
#studioHome svg{width:21px;height:21px}
#gear{background:none}
#pageName{flex:1;font-size:clamp(18px,5.5vw,26px);line-height:1.05;letter-spacing:-.05em;font-weight:850}
#status,.stagebar,#idle>.choices,#idle>h1,#idle>p,#manage,#prepareForm>#newFields>label:nth-of-type(2){display:none!important}
#connectionHub>.panel{margin:0!important;padding:0;border:0}
main:not([data-screen=setup]) #hubDetails,main:not([data-screen=setup]) #hubConnect,main:not([data-screen=setup]) #hubStatus,main:not([data-screen=setup]) #hubPending,main[data-screen=setup] #openSetup{display:none!important}
main:is([data-screen=setup],[data-screen=settings])>section:not(#connectionHub),main[data-screen=settings] #connectionHub,main:not(:is([data-screen=setup],[data-screen=new],[data-screen=folder],[data-screen=active],[data-screen=prepared])) #connectionHub{display:none!important}
#openSetup{font-size:13px;background:transparent;justify-content:flex-end;padding:0;border:0;min-height:40px}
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
JS=r"""
const en=document.documentElement.lang==='en', tr=(a,b)=>en?a:b;
const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
try{const font=new FontFace('DM',bytes(FONTDATA),{weight:'100 1000'});font.load().then(f=>document.fonts.add(f)).catch(()=>{})}catch{}
const gear=$('gear'),settings=$('settings'),manage=$('manage'),hub=$('connectionHub');
gear.onclick=()=>{settings.hidden=!settings.hidden;settings.open=!settings.hidden;if(settings.open)settings.scrollIntoView({block:'start'})};
settings.ontoggle=()=>{settings.hidden=!settings.open};
let expanded=false,providerSeen='',launchProject=false;
const parentRow=$('hubProvider').parentNode;
parentRow.append(manage);
const setupLink=document.createElement('button');setupLink.id='openSetup';setupLink.textContent=tr('AI setup ↗','Koneksi AI ↗');parentRow.append(setupLink);
$('hubDetails').before($('hubPending'));
$('prepareForm').after($('recent'));
$('existingFields').append($('phoneFolder'));
$('phoneFolder').onclick=()=>location.href='qpeo://storage';
$('activePath').after($('openNow'));
manage.onclick=()=>{
 if(!current.hub.running&&!expanded){connectAI();return}
 expanded=!expanded;drawHome(current)
};
function drawHome(d){
 const h=d.hub;if(!h)return;
 if(providerSeen!==h.provider){providerSeen=h.provider;expanded=false}
 if(h.pending?.length)expanded=true;
 const details=sectionName==='setup'||expanded||!!h.error;
 $('hubDetails').hidden=!h.ready||!details;
 $('hubConnect').hidden=!details&&d.device.configured;
 $('hubStatus').hidden=!details&&!h.running&&!h.error&&d.device.configured||(!details&&h.ready);
 manage.hidden=!d.device.configured;
 text('manage',details?tr('Close','Tutup'):h.ready?tr('MCP settings','Atur MCP'):h.running?tr('Connecting…','Menyambung…'):tr('Connect AI','Hubungkan AI'));
 $('hubConnect').disabled=h.running&&!h.ready;
 $('hubStop').disabled=['connecting','active','stopping'].includes(d.phase);
 text('prepare',mode==='new'?tr('Create & activate','Buat & aktifkan'):tr('Review files','Tinjau file'));
 text('openNow',tr('Open ','Buka ')+h.label);
 $('openNow').hidden=h.provider==='custom';
 if(! $('openNow').hidden)$('openNow').href=$('hubChat').href;
 if(d.phase==='active'&&launchProject){
  launchProject=false;
  if(d.prefs.auto&&h.provider!=='custom'&&!document.hidden)$('openNow').click()
 }
 if(['review','complete','idle'].includes(d.phase))launchProject=false;
 if(d.phase==='active')text('workHint',tr('Return here to review changes before saving.','Kembali ke sini untuk meninjau perubahan sebelum menyimpan.'));
 if(d.phase==='prepared')text('start',tr('Activate for ','Aktifkan untuk ')+h.label);
}
$('newMode').onclick=()=>{choose('new');drawHome(current);$('name').focus()};
$('existingMode').onclick=()=>{choose('existing');drawHome(current)};
const originalSubmit=$('prepareForm').onsubmit;
$('prepareForm').onsubmit=async e=>{
 e.preventDefault();if(!current||locked)return;
 if(!current.device.configured){gotoSection('settings');return}
 if(mode!=='new')return originalSubmit(e);
 if(!$('name').value.trim())$('name').value='Project-'+new Date().toISOString().replace(/[-:T]/g,'').slice(2,14);
 if(await act('prepare',{mode,name:$('name').value.trim(),parent:$('parent').value,scope:Number($('scope').value),readonly:$('readonly').checked,share:$('share').value.split('\n').map(s=>s.trim()).filter(Boolean)})){
  if(current.phase==='prepared'&&current.files.length===0)await runProject()
 }
};
async function runProject(){launchProject=true;if(!await act('start'))launchProject=false}
$('start').onclick=runProject;
$('next').onclick=async()=>{if(await act('reset')){$('name').value='';$('share').value='';choose('new');drawHome(current)}};
"""

CONTROLS=r"""
const veilDialog=document.createElement('div');
veilDialog.id='qpeoDialog';veilDialog.hidden=true;
veilDialog.innerHTML='<div class="dialogShade"></div><section role="dialog" aria-modal="true" aria-labelledby="dialogHeading" class="dialogPaper"><div class="dialogGrip"></div><h2 id="dialogHeading"></h2><div id="dialogContent"></div></section>';
document.body.append(veilDialog);
let dialogResolve=null,dialogFocus=null;
function closeDialog(result=false){
 if(veilDialog.hidden)return false;
 veilDialog.hidden=true;
 page.inert=inMenu;
 const resolve=dialogResolve;dialogResolve=null;
 dialogFocus?.focus({preventScroll:true});dialogFocus=null;
 resolve?.(result);return true
}
veilDialog.querySelector('.dialogShade').onclick=()=>closeDialog();
function openDialog(title){
 if(!veilDialog.hidden)closeDialog();
 dialogFocus=document.activeElement;
 $('dialogHeading').textContent=title;$('dialogContent').replaceChildren();
 veilDialog.hidden=false;page.inert=true
}
function dialogButton(label,fn,style=''){
 const b=document.createElement('button');b.type='button';b.textContent=label;b.className=style;b.onclick=fn;return b
}
function qpeoConfirm(copy){
 openDialog(tr('Confirm action','Konfirmasi tindakan'));
 const p=document.createElement('p');p.textContent=copy;
 const row=document.createElement('div');row.className='dialogActions';
 row.append(dialogButton(tr('Cancel','Batal'),()=>closeDialog()),dialogButton(tr('Continue','Lanjutkan'),()=>closeDialog(true),'dialogPrimary'));
 $('dialogContent').append(p,row);row.firstChild.focus();
 return new Promise(resolve=>dialogResolve=resolve)
}
const selectors=[];
for(const id of ['hubProvider','lang']){
 const select=$(id);if(!select)continue;
 const b=dialogButton('',()=>{
  if(select.disabled||locked)return;
  openDialog(select.getAttribute('aria-label')||tr('Language','Bahasa'));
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
syncSelectors();
const originalBusy=busy;
busy=function(value){originalBusy(value);syncSelectors()};
const prevRender=render;
render=function(d){prevRender(d);syncSelectors()};
const originalBack=window.qpeoBack;
window.qpeoBack=()=>closeDialog()||originalBack();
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
    s=s.replace('</style>',STYLE+'</style>').replace('#162b37','#f8f5eb')
    s=s.replace('</header>','''<button id="gear" aria-label="Settings" type="button"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M3 7h6m5 0h7M3 17h10m5 0h3"/><circle cx="11" cy="7" r="2.5"/><circle cx="15" cy="17" r="2.5"/></svg></button></header>''')
    s=s.replace('<details id="settings"','<details hidden id="settings"')
    s=s.replace('<section id="connectionHub"', '''<button id="manage" type="button"></button><section id="connectionHub"''')

    s=s.replace('<div id="existingFields"', '<button type="button" class="wide" id="phoneFolder">'+('Open Android folder' if en else 'Buka folder Android')+'</button><div id="existingFields"')
    s=s.replace('<section id="active" hidden>', '<section id="active" hidden><a class="action wide" id="openNow" hidden></a>')
    s=s.replace('id="calls" class="metric">0 panggilan</div><p>', 'id="calls" class="metric">0 panggilan</div><p id="workHint">')
    s=s.replace('id="calls" class="metric">0 calls</div><p>', 'id="calls" class="metric">0 calls</div><p id="workHint">')
    s=s.replace('placeholder="Example: night-market"','placeholder="Optional · auto-name"').replace('placeholder="contoh: ruang-bermain"','placeholder="Opsional · nama otomatis"')
    s=s.replace('drawSettings(d);','drawSettings(d);drawHome(d);')
    s=s.replace("setSelected('existing',f.path,f.name)", "choose('existing');setSelected('existing',f.path,f.name);drawHome(current);$('prepareForm').requestSubmit()")
    s=s.replace("launchAI=true;act", "expanded=true;launchAI=true;act")
    s=s.replace("$('settings').open=true;", "$('settings').hidden=false;$('settings').open=true;")
    s=s.replace("if(!secret)message",JS.replace('FONTDATA',json.dumps(font))+"\nif(!secret)message")
    s=s.replace('<div class="wordmark">Qpeo<span>.</span></div>','<button class="wordmark" id="studioHome" aria-label="Qpeo home"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M20 12H4m7-7-7 7 7 7"/></svg></button><strong id="pageName"></strong>')
    s=s.replace("const h=d.hub;if(!h)return;","const h=d.hub;if(!h)return;paintPage(d);")
    s=s.replace("if(!secret)message",STUDIO+"\nif(!secret)message")
    s=s.replace("if(!current?.device?.configured){","if(!current?.device?.configured){gotoSection('settings');")
    s=s.replace("settings').open=false;connectAI()", "settings').open=false;gotoSection('setup');connectAI()")
    s=re.sub(r"\.onclick=\(\)=>\{if\(confirm\(", ".onclick=async()=>{if(await qpeoConfirm(",s)
    s=s.replace("if(!confirm(","if(!await qpeoConfirm(")
    s=s.replace("if(!secret)message",CONTROLS+"\nif(!secret)message")
    return s.replace('Qpeo __VERSION__','Qpeo 0.17.0')
