package id.qpeo.viewporttest;
import android.app.Activity;
import android.content.*;
import android.graphics.*;
import android.os.SystemClock;
import android.util.Base64;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import id.qpeo.local.LiveViewport;
import id.qpeo.local.LocalRuntimeHost;
import java.io.*;
import org.json.*;
import org.junit.Test;
import org.junit.runner.RunWith;
import static org.junit.Assert.*;

@RunWith(AndroidJUnit4.class)
public class ViewportTest {
    private static final String ID="0123456789abcdef0123456789abcdef";
    private Context c;
    private JSONObject req(String op,JSONObject extra)throws Exception{
        extra.put("op",op).put("workspace",ID).put("revision",1);
        return new JSONObject(LiveViewport.request(c,extra.toString()));
    }
    private JSONObject observeUntil(int score,long before)throws Exception{
        long end=SystemClock.elapsedRealtime()+25000;
        JSONObject last=null;
        while(SystemClock.elapsedRealtime()<end){
            last=req("observe",new JSONObject());
            JSONObject state=last.optJSONObject("state");
            JSONObject project=state==null?null:state.optJSONObject("project_state");
            if(last.has("frame")&&project!=null&&project.optInt("score",-1)==score&&project.optBoolean("texture")&&project.optInt("threeRevision")==178&&project.optInt("meshCount")==1&&project.optBoolean("exportReady")&&last.optLong("sequence")>before)return last;
            SystemClock.sleep(300);
        }
        fail("Viewport not ready: "+(last==null?"null":last.toString().substring(0,Math.min(700,last.toString().length()))));return null;
    }
    @Test public void actualCompositorInputAndAsset()throws Exception{
        c=InstrumentationRegistry.getInstrumentation().getTargetContext();
        Intent launch=new Intent(c,SmokeActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        Activity a=InstrumentationRegistry.getInstrumentation().startActivitySync(launch);
        File root=new File(c.getCacheDir(),"qpeo-viewport-assets-smoke");root.mkdirs();
        File asset=new File(root,"texture.png");
        Bitmap texture=Bitmap.createBitmap(64,64,Bitmap.Config.ARGB_8888);texture.eraseColor(Color.BLUE);
        try(FileOutputStream f=new FileOutputStream(asset)){texture.compress(Bitmap.CompressFormat.PNG,100,f);}texture.recycle();
        try{
            String html="<meta name='viewport' content='width=device-width,initial-scale=1'><style>body{margin:0;background:#c02020}button{position:absolute;left:20px;top:20px;width:100px;height:70px}img{position:absolute;left:140px;top:20px;width:64px;height:64px}</style><button id='play'>Play</button><img id='img' src='texture.png'><script>window.qpeoVisualState={score:0,texture:false};const tex=document.getElementById('img'),btn=document.getElementById('play');tex.onload=()=>qpeoVisualState.texture=true;if(tex.complete&&tex.naturalWidth)qpeoVisualState.texture=true;btn.onclick=()=>{qpeoVisualState.score++;document.body.style.background='#20c020';btn.textContent='Played';console.log('played')};</script><script type='importmap'>{\"imports\":{\"three\":\"./_qpeo/three/build/three.module.js\",\"three/addons/\":\"./_qpeo/three/examples/jsm/\"}}</script><script type='module'>import * as THREE from 'three';import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';import {inspectScene} from './_qpeo/scene-state.mjs';const scene=new THREE.Scene();scene.add(new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshBasicMaterial()));qpeoVisualState.threeRevision=Number(THREE.REVISION);qpeoVisualState.meshCount=inspectScene(scene,null,null).meshes;console.log('Three ready',typeof GLTFLoader);import {stageArtifact} from './_qpeo/artifact.mjs';await stageArtifact('summary.csv','value,'+'7'.repeat(100000));qpeoVisualState.exportReady=true;</script>";
            JSONArray files=new JSONArray().put(new JSONObject().put("path","index.html").put("data",Base64.encodeToString(html.getBytes("UTF-8"),Base64.NO_WRAP)));
            JSONObject opened=req("open",new JSONObject().put("files",files).put("entry","index.html").put("width",480).put("height",480).put("asset_root",root.getAbsolutePath()).put("assets",new JSONArray().put("texture.png")));
            assertFalse(opened.toString(),opened.has("error"));
            JSONObject before=observeUntil(0,0);
            Bitmap red=decode(before);int p=red.getPixel(300,300);red.recycle();assertTrue("Before should be rendered red",Color.red(p)>Color.green(p)+40);
            JSONObject tap=req("input",new JSONObject().put("action","tap").put("x",70).put("y",50));assertTrue(tap.toString(),tap.optBoolean("accepted"));
            JSONObject after=observeUntil(1,before.getLong("sequence"));Bitmap green=decode(after);p=green.getPixel(300,300);green.recycle();assertTrue("After input should be rendered green",Color.green(p)>Color.red(p)+40);
            assertTrue(after.getJSONArray("console").toString().contains("played"));
            String job="0123456789abcdef";
            JSONObject ex=req("export",new JSONObject().put("job",job).put("outputs",new JSONArray().put("summary.csv")));assertTrue(ex.toString(),ex.optBoolean("pending"));
            JSONObject result=waitExport(job);
            JSONObject row=result.getJSONArray("artifacts").getJSONObject(0);
            File f=new File(row.getString("local_path"));assertEquals(100006,f.length());assertEquals(100006,row.getInt("bytes"));
            try(InputStream in=new FileInputStream(f)){assertEquals('v',in.read());}
            req("export_release",new JSONObject().put("job",job));assertFalse(f.exists());
        }finally{req("close",new JSONObject());asset.delete();root.delete();a.finish();}
        assertEquals("closed",req("status",new JSONObject()).getString("phase"));
    }
    private JSONObject waitExport(String job)throws Exception{
        for(int i=0;i<150;i++){JSONObject r=req("export_poll",new JSONObject().put("job",job));if(!r.optBoolean("pending")){assertFalse(r.toString(),r.has("error"));return r;}SystemClock.sleep(200);}
        fail("Export timed out");return null;
    }
    private JSONObject worker(String op,JSONObject q)throws Exception{
        q.put("op",op).put("workspace",ID);
        return new JSONObject(LocalRuntimeHost.request(c,q.toString()));
    }
    private JSONObject waitWorker(String job)throws Exception{
        for(int i=0;i<450;i++){JSONObject r=worker("poll",new JSONObject().put("job",job));if(!r.optBoolean("pending")){assertFalse(r.toString(),r.has("error"));assertEquals(r.toString(),0,r.getInt("exit_code"));return r;}SystemClock.sleep(200);}
        fail("Worker timed out");return null;
    }
    @Test public void actualWorkerArtifactRoundtrip()throws Exception{
        c=InstrumentationRegistry.getInstrumentation().getTargetContext();
        Activity a=InstrumentationRegistry.getInstrumentation().startActivitySync(new Intent(c,SmokeActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK));
        File root=new File(c.getCacheDir(),"qpeo-viewport-assets-worker");root.mkdirs();File input=new File(root,"input.csv");
        try(FileOutputStream out=new FileOutputStream(input)){out.write("value,42".getBytes("UTF-8"));}
        try{
            JSONObject registry=worker("packages",new JSONObject().put("query","pillow"));assertTrue(registry.toString(),registry.getJSONArray("packages").length()>0);
            String job="1111111111111111";
            JSONObject start=worker("start",new JSONObject().put("job",job).put("engine","javascript").put("seconds",90).put("files",new JSONArray()).put("packages",new JSONArray()).put("frame_path","renders/frame.png").put("assets",new JSONArray().put("input.csv")).put("asset_root",root.getAbsolutePath()).put("outputs",new JSONArray().put("output.csv")).put("script","await writeArtifact('output.csv',readText('input.csv')+'7'.repeat(100000));"));
            assertTrue(start.toString(),start.optBoolean("pending"));JSONObject row=waitWorker(job).getJSONArray("artifacts").getJSONObject(0);File f=new File(row.getString("local_path"));assertEquals(100008,f.length());assertEquals(100008,row.getInt("bytes"));worker("release_outputs",new JSONObject().put("job",job));assertFalse(f.exists());
            String pyjob="2222222222222222";
            JSONObject py=worker("start",new JSONObject().put("job",pyjob).put("engine","python").put("seconds",90).put("files",new JSONArray()).put("packages",new JSONArray()).put("frame_path","renders/frame.png").put("outputs",new JSONArray().put("analysis.csv")).put("script","import os\nopen(os.environ['QPEO_OUTPUT_DIR']+'/analysis.csv','wb').write(b'value,42\\n')"));
            assertTrue(py.toString(),py.optBoolean("pending"));JSONObject r=waitWorker(pyjob).getJSONArray("artifacts").getJSONObject(0);File pyFile=new File(r.getString("local_path"));assertEquals(9,pyFile.length());worker("release_outputs",new JSONObject().put("job",pyjob));assertFalse(pyFile.exists());
        }finally{worker("close",new JSONObject());input.delete();root.delete();a.finish();}
    }
    private Bitmap decode(JSONObject r)throws Exception{byte[] jpg=Base64.decode(r.getString("frame"),Base64.DEFAULT);Bitmap image=BitmapFactory.decodeByteArray(jpg,0,jpg.length);assertNotNull(image);return image;}
}
