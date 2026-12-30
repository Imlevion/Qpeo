"use strict";
let worker=null, result=null, current=null;
window.qpeoStart = (job) => {
  if (current) return false;
  result=null; current=job.job;
  if (!worker) worker=new Worker("worker.js");
  worker.onmessage=e=>{if(e.data&&e.data.job===current){result=e.data;current=null;}};
  worker.onerror=e=>{result={job:current,exit_code:1,output:"Local worker failed: "+String(e.message).slice(0,500)};current=null;worker.terminate();worker=null;};
  worker.postMessage(job);return true;
};
window.qpeoPoll=()=>JSON.stringify(result);
window.qpeoCancel=()=>{if(worker)worker.terminate();worker=null;current=null;result=null;};
