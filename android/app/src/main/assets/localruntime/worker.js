"use strict";
let py=null;
const MAX_OUT=12000, MAX_FRAME=2*1024*1024;
const validPath=p=>typeof p==="string"&&p.length<=240&&!p.includes("\\")&&p.split("/").every(x=>x&&!x.startsWith("."));
const decode=s=>Uint8Array.from(atob(s),c=>c.charCodeAt(0));
function encode(a){let s="";for(let i=0;i<a.length;i+=8192)s+=String.fromCharCode(...a.subarray(i,i+8192));return btoa(s);}
function mkdir(fs,path){let cur="";for(const part of path.split("/").filter(Boolean)){cur+="/"+part;try{fs.mkdir(cur)}catch(e){if(!fs.analyzePath(cur).exists)throw e;}}}
function rmTree(fs,path){if(!fs.analyzePath(path).exists)return;for(const n of fs.readdir(path).filter(x=>x!=="."&&x!=="..")){const p=path+"/"+n;const stat=fs.stat(p);if(fs.isDir(stat.mode))rmTree(fs,p);else fs.unlink(p);}fs.rmdir(path);}
self.onmessage=async({data:j})=>{
  let output="",exit_code=0,frame=null;
  const log=(...items)=>{if(output.length<MAX_OUT)output+=(items.map(String).join(" ")+"\n").slice(0,MAX_OUT-output.length);};
  try{
    if(!validPath(j.frame_path)||!j.frame_path.startsWith("renders/"))throw Error("Invalid frame path");
    const files=new Map();
    for(const item of j.files){if(!validPath(item.path))throw Error("Invalid source path");files.set(item.path,decode(item.data));}
    if(j.engine==="python"){
      if(!py){importScripts("pyodide/pyodide.js");py=await loadPyodide({indexURL:new URL("pyodide/",self.location.href).href,stdout:log,stderr:log});}
      py.setStdout({batched:log});py.setStderr({batched:log});
      if(j.packages.length)await py.loadPackage(j.packages);
      const fs=py.FS;fs.chdir("/");mkdir(fs,"/work/project");mkdir(fs,"/work/renders");
      for(const [p,b] of files){const target="/work/project/"+p;mkdir(fs,target.substring(0,target.lastIndexOf("/")));fs.writeFile(target,b);}
      fs.chdir("/work/project");
      await py.runPythonAsync("import os,sys\nos.environ['QPEO_PROJECT']='/work/project'\nos.environ['QPEO_RENDER_DIR']='/work/renders'\nif '/work/project' not in sys.path: sys.path.insert(0,'/work/project')");
      const globals=py.toPy({__name__:"__main__"});
      try{const r=await py.runPythonAsync(j.script,{globals});if(r&&typeof r.destroy==="function")r.destroy();}
      finally{globals.destroy();}
      const path="/work/"+j.frame_path;
      if(fs.analyzePath(path).exists){const bytes=fs.readFile(path);if(bytes.length>MAX_FRAME)throw Error("Render exceeds 2 MiB; reduce dimensions");frame=encode(bytes);}
    }else if(j.engine==="javascript"){
      const values=new Map();
      const readText=p=>{if(!files.has(p))throw Error("Unknown source file");return new TextDecoder().decode(files.get(p));};
      const writeFrame=async(path,data)=>{if(!validPath(path)||!path.startsWith("renders/"))throw Error("Invalid output path");const b=data instanceof Blob?new Uint8Array(await data.arrayBuffer()):new Uint8Array(data);if(b.length>MAX_FRAME)throw Error("Frame exceeds 2 MiB");values.set(path,b);};
      const AsyncFunction=Object.getPrototypeOf(async function(){}).constructor;
      await new AsyncFunction("readText","writeFrame","console",j.script)(readText,writeFrame,{log,error:log,warn:log});
      if(values.has(j.frame_path))frame=encode(values.get(j.frame_path));
    }else throw Error("Unsupported local engine");
  }catch(e){exit_code=1;log(String(e&&e.stack||e).slice(0,2000));}
  self.postMessage({job:j.job,exit_code,output:output.slice(0,MAX_OUT),frame});
};
