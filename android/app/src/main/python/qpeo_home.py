"""Touch-first Android home. Assets embedded locally from the owner's Sieve design."""
from qpeo_font import DATA as font
from qpeo_objects import DATA as objects
import json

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
"""
JS=r"""
const en=document.documentElement.lang==='en', tr=(a,b)=>en?a:b;
const bytes=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
try{const font=new FontFace('DM',bytes(FONTDATA),{weight:'100 1000'});font.load().then(f=>document.fonts.add(f)).catch(()=>{})}catch{}
const art=$('art'),ctx=art.getContext('2d');
async function paintObjects(){
 const pics=await Promise.all(OBJECTS.map(s=>createImageBitmap(new Blob([bytes(s)],{type:'image/webp'}))));
 const positions=[[126,158,237,-.22],[416,146,261,.17],[740,141,313,.78],[290,187,149,0],[571,191,178,.24]];
 for(const i of [2,0,1,3,4]){
  const [x,y,size,angle]=positions[i];ctx.save();ctx.translate(x,y);ctx.rotate(angle);
  ctx.shadowColor='#49291235';ctx.shadowBlur=16;ctx.shadowOffsetY=14;
  ctx.drawImage(pics[i],-size/2,-size/2,size,size);ctx.restore();pics[i].close()
 }
}
paintObjects().catch(()=>art.hidden=true);
const gear=$('gear'),settings=$('settings'),manage=$('manage'),hub=$('connectionHub');
gear.onclick=()=>{settings.hidden=!settings.hidden;settings.open=!settings.hidden;if(settings.open)settings.scrollIntoView({block:'start'})};
settings.ontoggle=()=>{settings.hidden=!settings.open};
let expanded=false,providerSeen='',launchProject=false;
const parentRow=$('hubProvider').parentNode;
parentRow.append(manage);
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
 const details=expanded||!!h.error;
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
 if(!current.device.configured){settings.hidden=false;settings.open=true;settings.scrollIntoView();return}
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

def home(s,language):
    en=language=='en'
    s=s.replace('</style>',STYLE+'</style>').replace('#162b37','#f8f5eb')
    s=s.replace('</header>','''<button id="gear" aria-label="Settings" type="button"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><path d="M3 7h6m5 0h7M3 17h10m5 0h3"/><circle cx="11" cy="7" r="2.5"/><circle cx="15" cy="17" r="2.5"/></svg></button></header>''')
    s=s.replace('<details id="settings"','<details hidden id="settings"')
    s=s.replace('<section id="connectionHub"', '''<button id="manage" type="button"></button><section id="connectionHub"''')
    s=s.replace('<section id="idle">','''<section id="idle"><canvas id="art" aria-hidden="true" width="900" height="318"></canvas>''')
    s=s.replace('<div id="existingFields"', '<button type="button" class="wide" id="phoneFolder">'+('Open Android folder' if en else 'Buka folder Android')+'</button><div id="existingFields"')
    s=s.replace('<section id="active" hidden>', '<section id="active" hidden><a class="action wide" id="openNow" hidden></a>')
    s=s.replace('id="calls" class="metric">0 panggilan</div><p>', 'id="calls" class="metric">0 panggilan</div><p id="workHint">')
    s=s.replace('id="calls" class="metric">0 calls</div><p>', 'id="calls" class="metric">0 calls</div><p id="workHint">')
    s=s.replace('placeholder="Example: night-market"','placeholder="Optional · auto-name"').replace('placeholder="contoh: ruang-bermain"','placeholder="Opsional · nama otomatis"')
    s=s.replace('drawSettings(d);','drawSettings(d);drawHome(d);')
    s=s.replace("setSelected('existing',f.path,f.name)", "choose('existing');setSelected('existing',f.path,f.name);drawHome(current);$('prepareForm').requestSubmit()")
    s=s.replace("launchAI=true;act", "expanded=true;launchAI=true;act")
    s=s.replace("$('settings').open=true;", "$('settings').hidden=false;$('settings').open=true;")
    s=s.replace("if(!secret)message",JS.replace('FONTDATA',json.dumps(font)).replace('OBJECTS',json.dumps(objects))+"\nif(!secret)message")
    return s.replace('Qpeo __VERSION__','Qpeo 0.14.0')
