"""Android-specific panel controls. Credentials only enter through native UI."""
_original=None
SETTINGS="""<details id="settings" class="panel" style="margin:0 0 16px">
<summary style="font-size:17px;font-weight:600">Settings &amp; device</summary>
<h2>ngrok account</h2><p id="accountState"></p>
<p>Sign in, copy your authtoken, then return here. Only paste it into the secure Android dialog. ngrok handles HTTPS traffic and can see shared data.</p>
<div class="row"><button type="button" id="login">Sign in</button><button type="button" id="token">Manage token</button></div>
<label for="lang">Language</label><select id="lang"><option value="en">English</option><option value="id">Bahasa Indonesia</option></select>
<label class="check"><input type="checkbox" id="auto">Open AI app automatically when project starts</label>
<label class="check"><input type="checkbox" id="safe">Start projects read-only</label>
<button id="savePrefs" class="wide">Save settings</button>
<h2>This device</h2><div id="deviceInfo" style="white-space:pre-line;line-height:1.7"></div>
<p>Files and tools run on this phone. Your AI provider runs the model.</p>
</details>"""
MANUAL="""<details id="manualOAuth" hidden style="margin-top:14px"><summary>Manual OAuth setup</summary>
<p>In your AI connector dialog, copy the redirect URI and paste it here. Create credentials, then copy each value into the matching OAuth field. Never paste them into a chat.</p>
<label for="manualRedirect">Redirect URI</label><input id="manualRedirect" type="url" autocomplete="off" spellcheck="false" placeholder="https://...">
<button id="createOAuth" class="wide" type="button">Create OAuth credentials</button>
<div id="manualCredentials" hidden><p id="manualReady">Credentials ready. Use the buttons below.</p>
<div class="row"><button id="copyClientID" type="button">Copy Client ID</button><button id="copyClientSecret" type="button">Copy Client Secret</button></div></div>
<p id="oauthWarning" class="notice" hidden></p><p id="mcpDiagnostic" class="notice" hidden></p></details>"""
SCRIPT=r"""
let firstSettings=true,launchAI=false,awaitingLogin=false,lastOAuthProvider=null;
function drawSettings(d){
 const m=d.device,p=d.prefs;
 if(!m||!p)return;
 if(firstSettings){
  firstSettings=false;$('lang').value=p.language;$('auto').checked=p.auto;$('safe').checked=p.readOnly;
  $('scope').value=p.scope||64;
 }
 text('s2',d.hub.label);
 const h=d.hub,showManual=h.ready&&['gemini','chatgpt'].includes(h.provider);
 $('manualOAuth').hidden=!showManual;
 if(lastOAuthProvider!==h.provider){$('manualRedirect').value='';$('manualOAuth').open=false;lastOAuthProvider=h.provider;}
 $('manualCredentials').hidden=!h.manual_registered;
 $('oauthWarning').hidden=!h.credential_warning;text('oauthWarning',h.credential_warning);
 $('mcpDiagnostic').hidden=!h.mcp_diagnostic;text('mcpDiagnostic',h.mcp_diagnostic);
 if(!showManual)$('manualOAuth').open=false;
 text('accountState',m.configured?'Authtoken saved on this phone':'No account connected');
 $('token').disabled=d.hub.running;
 text('deviceInfo',m.model+' · Android '+m.android+'\n'+m.cores+' CPU cores available\n'+m.available+' / '+m.total+' MiB RAM available\n'+(m.free/1024).toFixed(1)+' GiB free in app storage');
 if(d.hub.error)launchAI=false;
 if(d.hub.ready&&launchAI){
  launchAI=false;
  // Pairing never sends the user away from Qpeo. Connector settings
  // and the app itself are independent, explicit destinations.
  // The auto preference applies only when a project becomes active.
 }
}
$('createOAuth').onclick=async()=>{
 const redirect=$('manualRedirect').value.trim();
 if(!redirect){message('Paste the redirect URI from the AI setup dialog.');return;}
 await act('hub_manual',{redirect});
};
$('copyClientID').onclick=()=>{location.href='qpeo://copy-client-id'};
$('copyClientSecret').onclick=()=>{location.href='qpeo://copy-client-secret'};
$('login').onclick=()=>{awaitingLogin=true;location.href='qpeo://account'};
$('token').onclick=()=>{if(!current.hub.running)location.href='qpeo://token'};
document.addEventListener('visibilitychange',()=>{if(!document.hidden&&awaitingLogin){awaitingLogin=false;accountBox.open=true;$('token').focus()}});
async function accountSaved(saved){await refresh();if(saved){accountBox.open=false;connectAI()}}
function connectAI(){
 if(!current?.device?.configured){accountBox.open=true;return}
 launchAI=true;act('hub_connect').then(ok=>{if(!ok)launchAI=false});
}
$('savePrefs').onclick=async()=>{
 const language=$('lang').value;
 if(!$('scope').reportValidity())return;
 if(await act('settings',{language,scope:Number($('scope').value),auto:$('auto').checked,readOnly:$('safe').checked})){
  $('savePrefs').disabled=true;
  location.reload()
 }
};
setInterval(()=>{if($('settings').open&&!document.hidden&&!pollTimer)refresh()},2500);
"""
EN="""Tahapan proyek|Project steps
Tinjau hasil AI.|Review changes
Tinjau|Review
Simpan ke proyek|Save to project
Simpan perubahan yang ditinjau ke folder asli?|Save these changes to the original folder?
Simpan|Save
Koneksi AI|AI connection
Pilih AI, lalu siapkan koneksi.|Connect your ngrok account to set up MCP.
Pilih AI|Choose AI
MCP lain|Other MCP
Siapkan koneksi|Connect
Siapkan OAuth|Pair again
URL MCP|MCP URL
Kunci akses lokal (Bearer)|Local access key (Bearer)
Buka chat|Open chat
Opsi koneksi|Connection options
URL tetap selama tunnel berjalan. Hanya AI yang dipilih mendapat proyek aktif. Chat lama yang memakai koneksi sama dapat mengakses proyek aktif jika tool diizinkan.|Only the selected AI gets project access. Older chats with permission on the same connector may also access the active project.
Cabut izin AI ini? Connector perlu dihubungkan ulang.|Revoke access and require pairing again?
Cabut izin AI|Revoke access
Tutup tunnel? URL konektor akan berubah saat dibuka lagi.|Close the tunnel? You may need to authorize your connector again.
Tutup tunnel|Disconnect
Kerjakan proyek baru.|Your workspace
Pilih folder yang ingin AI kerjakan. File tetap di HP.|Choose a local folder for your project.
Buat proyek|New project
Folder yang ada|Existing folder
Nama proyek|Project name
contoh: ruang-bermain|Example: night-market
Lokasi penyimpanan|Save location
Projects (disarankan)|Projects (recommended)
Ubah|Change
Folder proyek dibuat otomatis di sini.|A new project folder will be created here.
Folder proyek|Project folder
Pilih folder proyek terlebih dahulu.|Select a project folder first.
Pilih folder dari daftar, tanpa mengetik path.|Choose a folder below.
Pilih folder proyek yang sudah ada.|Choose an existing project folder.
Pilih folder ini|Use this folder
Pilih folder|Choose folder
Jelajahi|Browse
Pengaturan lanjutan|Advanced options
Path manual (opsional)|Custom path (optional)
Gunakan|Use
Penyimpanan snapshot (MiB)|Snapshot budget (MiB)
Hanya baca; jangan izinkan AI membuat atau mengedit file|Read only · block AI edits and new files
File tertentu (opsional, satu path per baris)|Selected files (optional, one path per line)
Lanjutkan|Continue
Pilih lokasi ini|Use this location
Pilih lokasi.|Choose location
Pilih tempat menyimpan proyek baru.|Choose where to save your project.
Naik|Up
Folder ini kosong.|This folder is empty.
Lihat folder berikutnya|More folders
Kembali|Back
Siap dihubungkan.|Ready to connect
Lihat daftar file|View files
Hanya sumber terpilih yang dibagikan saat diminta AI melalui relay HTTPS. Perubahan tidak menyentuh folder asli sebelum lu menyetujuinya.|Selected content is shared with the AI through ngrok on request. Review edits before saving to the original folder.
Batalkan koneksi|Cancel connection
Batal|Cancel
Hubungkan Claude|Connect AI
Menghubungkan|Connecting
Menunggu koneksi sementara. Biarkan Termux berjalan.|Waiting for the secure connection. Qpeo runs in the background.
Kerjakan proyek langsung di Claude. Kalau sudah, kembali ke sini.|Continue in your AI chat. Return here to review edits.
Hentikan dan tinjau perubahan|Stop and review
Menutup koneksi|Disconnecting
Menutup|Closing
Menunggu panggilan terakhir selesai agar file bisa ditinjau.|Finishing the last tool call.
Lihat bagian berikutnya|Show more
Buang perubahan|Discard changes
Proyek tersimpan.|Project saved
Buka hasil web|Preview website
Buka preview lokal|Open preview
Proyek berikutnya|Next project
HP lokal|On device
Tutup Qpeo? Perubahan yang belum disimpan dibuang.|Close Qpeo and discard unsaved changes?
Tutup Qpeo|Close Qpeo
Koneksi lokal gagal|Local connection failed
Menyiapkan tunnel lokal|Starting tunnel
MCP terverifikasi oleh panggilan masuk.|AI connected successfully.
MCP publik sudah merespons. Tambahkan connector pada AI pilihan.|Public MCP verified. Add the connector in your AI settings.
Tambahkan URL MCP. Pilih OAuth otomatis (DCR) atau API key / Authorization: Bearer. Jika OAuth, cocokkan kode dan setujui di Qpeo.|Add the MCP URL. Use automatic OAuth or Bearer authentication. For OAuth, match the code in Qpeo.
Tambahkan URL MCP sebagai custom connector (OAuth). Setelah AI membuka halaman izin, cocokkan kode dan setujui di Qpeo.|Add the MCP URL using OAuth. Match the code and approve in Qpeo.
Tambahkan URL MCP sebagai custom connector. Pilih API key / Authorization: Bearer, lalu gunakan kunci Qpeo. Ini bukan API key model.|Add the MCP URL with the Qpeo Bearer key. Keep your ngrok token private.
Permintaan |Request from 
 · kode | · code 
Izinkan|Allow
Cocokkan kode |Match code 
 dengan halaman OAuth.| with the OAuth page.
Tolak|Deny
proyek aktif|active project
Aktifkan proyek|Activate project
 · aktif| · active
Lokal|Local
Folder terakhir dan Projects|Recent folders
File yang terpilih untuk dibaca AI.|Files selected for AI access.
Folder kosong. AI bisa membuat source baru.|Empty folder. AI can create new files if editing is enabled.
Belum ada file|No files yet
 panggilan| calls
 file akan berubah. Buka tiap file untuk melihat diff.| files changed. Tap a file to review.
Tidak ada perubahan untuk disimpan.|No changes to save.
Baru|New
Perubahan dikembalikan.|Changes restored.
Sebagian perubahan diterapkan.|Partially saved.
Sesi selesai.|Session ended
 file disimpan dan diverifikasi.| files saved and verified.
Perubahan sebagian: |Partial changes: 
periksa backup.|check backup.
Rollback selesai.|Rollback complete.
Folder asli tidak diubah.|Original folder unchanged.
Proyek baru akan dibuat di lokasi ini.|Your project will be created here.
Kembalikan perubahan dari backup? File yang sudah berubah setelahnya tidak akan ditimpa.|Restore backup? Files edited later will be preserved.
Salin|Copy
Buka|Open"""
ID="""Manual OAuth setup|Pengaturan OAuth manual
In your AI connector dialog, copy the redirect URI and paste it here. Create credentials, then copy each value into the matching OAuth field. Never paste them into a chat.|Salin URI pengalihan dari dialog konektor AI, lalu tempel di sini. Buat kredensial dan salin ke kolom OAuth yang sesuai. Jangan kirim ke chat.
Redirect URI|URI pengalihan
Create OAuth credentials|Buat kredensial OAuth
Credentials ready. Use the buttons below.|Kredensial siap disalin.
Copy Client ID|Salin Client ID
Copy Client Secret|Salin Client Secret
Paste the redirect URI from the AI setup dialog.|Tempel URI pengalihan dari dialog AI.
Settings &amp; device|Pengaturan &amp; perangkat
ngrok account|Akun ngrok
Sign in, copy your authtoken, then return here. Only paste it into the secure Android dialog. ngrok handles HTTPS traffic and can see shared data.|Masuk, salin authtoken, lalu kembali. Tempel hanya di dialog Android. ngrok menangani HTTPS dan dapat melihat data yang dibagikan.
Sign in|Masuk
Manage token|Kelola token
Language|Bahasa
Open AI app automatically when project starts|Buka aplikasi AI otomatis saat proyek dimulai
Start projects read-only|Mulai proyek dalam mode baca saja
Save settings|Simpan pengaturan
This device|Perangkat ini
Files and tools run on this phone. Your AI provider runs the model.|File dan alat diproses di HP ini. Model berjalan di penyedia AI.
Authtoken saved on this phone|Authtoken tersimpan di HP
No account connected|Akun belum terhubung
CPU cores available|inti CPU tersedia
MiB RAM available|MiB RAM tersedia
GiB free in app storage|GiB kosong di penyimpanan aplikasi"""
def translate(s,table):
    for row in sorted(table.splitlines(),key=lambda line:-len(line.split('|')[0])):
        a,b=row.split('|');s=s.replace(a,b)
    return s

def panel_html(original,language):
    global _original
    if _original is None:_original=original
    s=_original.replace('>Claude</div>','>AI</div>').replace('target="_blank"','target="_self"')
    s=s.replace('https://chatgpt.com/plugins','https://chatgpt.com').replace('https://gemini.google.com/apps','https://gemini.google.com')
    s=s.replace("if(d.notice)message(d.notice);","if(d.notice)message(d.notice);")
    s=s.replace("if(phase==='idle'&&changed)", "drawSettings(d);if(phase==='idle'&&changed)")
    s=s.replace("()=>act('hub_connect')","connectAI")
    s=s.replace("if(!secret)message",SCRIPT+"\nif(!secret)message")
    s=s.replace('<div id="hubPending"></div>', '<div id="hubPending"></div>'+MANUAL)
    s=s.replace('<div class="stagebar"',SETTINGS+'<div class="stagebar"')
    s=s.replace('Tutup tunnel? URL konektor akan berubah saat dibuka lagi.','Tutup tunnel? URL konektor akan berubah saat dibuka lagi.' if language=='en' else 'Tutup tunnel? Koneksi mungkin perlu izin ulang.')
    if language=='en':s=translate(s,EN).replace('lang="id"','lang="en"')
    else:s=translate(s,ID)
    from qpeo_home import home
    return home(s,language)
