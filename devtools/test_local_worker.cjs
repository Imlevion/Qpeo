const vm=require("node:vm");
const fs=require("node:fs");
const assert=require("node:assert/strict");
let result;
const context={TextDecoder,Uint8Array,Blob,atob,btoa,Map,URL,self:{postMessage:r=>{result=r;}}};
vm.createContext(context);
vm.runInContext(fs.readFileSync("android/app/src/main/assets/localruntime/worker.js","utf8"),context);
(async()=>{
  await context.self.onmessage({data:{job:"test",engine:"javascript",files:[{path:"main.txt",data:btoa("hello")}],packages:[],frame_path:"renders/frame.png",script:'console.log(readText("main.txt")); await writeFrame("renders/frame.png",new Uint8Array([1,2,3]));'}});
  assert.equal(result.exit_code,0);assert.equal(result.output,"hello\n");assert.equal(result.frame,"AQID");
  await context.self.onmessage({data:{job:"bad",engine:"javascript",files:[],packages:[],frame_path:"renders/frame.png",script:'await writeFrame("../bad.png",new Uint8Array([1]));'}});
  assert.equal(result.exit_code,1);assert.equal(result.frame,null);
  const parts=[];context.self.postMessage=r=>parts.push(r.log_part??r.output);
  await context.self.onmessage({data:{job:"long",engine:"javascript",files:[],packages:[],frame_path:"renders/frame.png",script:'console.log("a".repeat(11999)+"🔥"+"x".repeat(50000)+"END");'}});
  assert.equal(parts.join(""),"a".repeat(11999)+"🔥"+"x".repeat(50000)+"END\n");
  assert(parts.length>4);
  console.log("Local JavaScript worker: PASS");
})().catch(err=>{console.error(err);process.exit(1);});
