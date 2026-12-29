"""Optional JS syntax and UI state-wiring tests; no browser or user credentials."""
import json,re,runpy,shutil,subprocess,tempfile
from html.parser import HTMLParser
from pathlib import Path
node=shutil.which('node')
if not node:
    print('Panel JS checks: skipped (Node not installed)')
else:
    m=runpy.run_path('qpeo-universal.py');html=m['PANEL_HTML']
    class IDs(HTMLParser):
        def __init__(self):super().__init__();self.ids=[]
        def handle_starttag(self,tag,attrs):
            a=dict(attrs)
            if 'id' in a:self.ids.append(a['id'])
    parser=IDs();parser.feed(html)
    assert len(set(parser.ids))==len(parser.ids)
    js=html.split('<script>',1)[1].split('</script>',1)[0]
    assert set(re.findall(r"\$\('([^']+)'\)",js))<=set(parser.ids)
    harness=r"""
const vm=require('vm'),assert=require('assert'),fs=require('fs');
const ids=JSON.parse(process.argv[2]);const js=fs.readFileSync(process.argv[3],'utf8');
const make=()=>({textContent:'',value:'',hidden:false,disabled:false,dataset:{},classList:{toggle(){}},children:[],setAttribute(){},append(...a){this.children.push(...a)},replaceChildren(...a){this.children=a},focus(){},select(){}});
const elements=Object.fromEntries(ids.map(id=>[id,make()]));
let next={phase:'idle',recent:[]};const requests=[];
const document={getElementById:id=>elements[id],querySelectorAll:()=>[],createElement:make,body:make()};
const context={document,location:{hash:'#private'},fetch:async(_,arg)=>{requests.push(JSON.parse(arg.body));return {ok:true,json:async()=>next}},setInterval:()=>1,clearInterval(){},setTimeout(){},navigator:{},confirm:()=>true,console};
vm.createContext(context);vm.runInContext(js,context);
(async()=>{
 await new Promise(resolve=>setImmediate(resolve));
 assert.equal(elements.idle.hidden,false);
 next={path:'/home/Projects',label:'Projects',parent:'/home',roots:[{name:'Projects',path:'/home/Projects'}],items:[{name:'Games',path:'/home/Projects/Games'}],next_offset:null,selectable:true};
 await elements.pickParent.onclick();await new Promise(resolve=>setImmediate(resolve));assert.equal(requests.at(-1).action,'browse');assert.equal(elements.picker.hidden,false);assert.equal(elements.pickerItems.children.length,1);
 elements.pickerChoose.onclick();assert.equal(elements.parent.value,'/home/Projects');assert.equal(elements.picker.hidden,true);
 elements.name.value='test';elements.parent.value='~/Projects';elements.scope.value='64';
 next={phase:'prepared',folder:'/home/Projects/test',files:[]};
 elements.prepareForm.onsubmit({preventDefault(){}});await new Promise(resolve=>setImmediate(resolve));
 assert.equal(requests.at(-1).action,'prepare');assert.equal(elements.prepared.hidden,false);
 next={phase:'active',folder:'/home/Projects/test',url:'https://example.invalid/mcp',key:'private-key',calls:2};
 await elements.start.onclick();assert.equal(elements.key.value,'private-key');assert.equal(elements.active.hidden,false);
 next={phase:'review',folder:'/home/Projects/test',changes:[{path:'index.html',new:true}]};
 await elements.stop.onclick();assert.equal(elements.key.value,'');assert.equal(elements.review.hidden,false);assert.equal(elements.changes.children.length,1);
 next={phase:'complete',folder:'/home/Projects/test',result:{applied:true,verified:true,files:['index.html'],backup:'id'},preview_available:true};
 elements.apply.onclick();await new Promise(resolve=>setImmediate(resolve));assert.equal(elements.complete.hidden,false);assert.equal(elements.completeTitle.textContent,'Proyek tersimpan.');assert.equal(elements.previewArea.hidden,false);
 next={phase:'idle',recent:[]};await elements.next.onclick();assert.equal(elements.idle.hidden,false);console.log('Panel JS UI state wiring: PASS');
})().catch(e=>{console.error(e);process.exitCode=1});
"""
    with tempfile.TemporaryDirectory() as td:
        path=Path(td)/'panel.js';path.write_text(js)
        script=Path(td)/'test.js';script.write_text(harness)
        subprocess.run([node,'--check',str(path)],check=True)
        subprocess.run([node,str(script),json.dumps(parser.ids),str(path)],check=True,timeout=10)
