// Holds only explicit requested outputs in the project renderer. Native Qpeo reads bounded chunks.
const staged=new Map();let batch=[];
const MAX=8*1024*1024,TOTAL=16*1024*1024;
export async function stageArtifact(name,value){
  if(typeof name!=="string"||name.length>180||name.split("/").some(p=>!p||p.startsWith(".")||p.includes("\\")))throw Error("Invalid output name");
  const data=typeof value==="string"?new TextEncoder().encode(value):value instanceof Blob?new Uint8Array(await value.arrayBuffer()):value instanceof ArrayBuffer?new Uint8Array(value):new Uint8Array(value);
  if(!data.length||data.length>MAX||staged.size>=8&&!staged.has(name)||[...staged].filter(([n])=>n!==name).reduce((sum,[,b])=>sum+b.length,0)+data.length>TOTAL)throw Error("Artifact budget exceeded");
  staged.set(name,data.slice());return {name,bytes:data.length};
}
window.__qpeoArtifactManifest=names=>{
  if(!Array.isArray(names)||names.length>8)return null;
  batch=names.map(name=>({name,data:staged.get(name)}));if(batch.some(x=>!x.data))return null;
  return JSON.stringify(batch.map(x=>({name:x.name,bytes:x.data.length})));
};
window.__qpeoArtifactChunk=(index,offset,length)=>{
  const entry=batch[index];if(!entry||!Number.isInteger(offset)||!Number.isInteger(length)||offset<0||length<1||length>49152)return null;
  const b=entry.data.subarray(offset,offset+length);let s="";for(let i=0;i<b.length;i+=8192)s+=String.fromCharCode(...b.subarray(i,i+8192));return btoa(s);
};
