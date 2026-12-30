// Optional structured Three.js telemetry; called by a project's update loop.
const xyz=v=>v?[v.x,v.y,v.z].map(x=>Math.round(x*1000)/1000):null;
export function inspectScene(scene,camera,renderer,extra={}) {
  let count=0,meshes=0,bones=0,skinned=0,lights=0,objects=[];
  scene.traverse(o=>{
    count++;if(o.isMesh)meshes++;if(o.isBone)bones++;if(o.isSkinnedMesh)skinned++;if(o.isLight)lights++;
    if(objects.length<15&&(o.isMesh||o.isBone||o.isLight))objects.push({
      name:String(o.name||o.type).slice(0,45),type:o.type,visible:o.visible,position:xyz(o.position),
      vertices:o.geometry?.attributes?.position?.count??0,
      bones:o.skeleton?.bones?.length??0
    });
  });
  return {objects_total:count,meshes,bones,skinned,lights,camera:{position:xyz(camera?.position),type:camera?.type},render:renderer?{calls:renderer.info.render.calls,triangles:renderer.info.render.triangles,textures:renderer.info.memory.textures}:null,objects,...extra};
}
