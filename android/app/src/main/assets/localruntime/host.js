"use strict";
let worker=null, result=null, current=null, artifacts=[];
window.qpeoStart = (job) => {
  if (current) return false;
  result=null;artifacts=[]; current=job.job;
  if (!worker) worker=new Worker("worker.js");
  worker.onmessage=e=>{if(e.data&&e.data.job===current){artifacts=e.data.artifacts||[];result={...e.data,artifacts:artifacts.map(a=>({name:a.name,bytes:a.data.length}))};current=null;}};
  worker.onerror=e=>{result={job:current,exit_code:1,output:"Local worker failed: "+String(e.message).slice(0,500)};current=null;worker.terminate();worker=null;};
  worker.postMessage(job);return true;
};
window.qpeoPoll=()=>JSON.stringify(result);
window.qpeoCancel=()=>{if(worker)worker.terminate();worker=null;current=null;result=null;};

window.qpeoArtifactChunk=(index,offset,length)=>{
  const a=artifacts[index];if(!a||!Number.isInteger(offset)||!Number.isInteger(length)||offset<0||length<1||length>49152) return null;
  const bytes=a.data.subarray(offset,offset+length);let s="";for(let i=0;i<bytes.length;i+=8192)s+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(s);
};
