package id.qpeo.viewporttest;
import android.app.Activity;
import android.content.*;
import android.graphics.*;
import android.os.SystemClock;
import android.util.Base64;
import androidx.test.ext.junit.runners.AndroidJUnit4;
import androidx.test.platform.app.InstrumentationRegistry;
import id.qpeo.local.LiveViewport;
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
            if(last.has("frame")&&project!=null&&project.optInt("score",-1)==score&&project.optBoolean("texture")&&project.optInt("threeRevision")==178&&project.optInt("meshCount")==1&&last.optLong("sequence")>before)return last;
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
            String html="<meta name='viewport' content='width=device-width,initial-scale=1'><style>body{margin:0;background:#c02020}button{position:absolute;left:20px;top:20px;width:100px;height:70px}img{position:absolute;left:140px;top:20px;width:64px;height:64px}</style><button id='play'>Play</button><img id='img' src='texture.png'><script>window.qpeoVisualState={score:0,texture:false};const tex=document.getElementById('img'),btn=document.getElementById('play');tex.onload=()=>qpeoVisualState.texture=true;if(tex.complete&&tex.naturalWidth)qpeoVisualState.texture=true;btn.onclick=()=>{qpeoVisualState.score++;document.body.style.background='#20c020';btn.textContent='Played';console.log('played')};</script><script type='importmap'>{\"imports\":{\"three\":\"./_qpeo/three/build/three.module.js\",\"three/addons/\":\"./_qpeo/three/examples/jsm/\"}}</script><script type='module'>import * as THREE from 'three';import {GLTFLoader} from 'three/addons/loaders/GLTFLoader.js';import {inspectScene} from './_qpeo/scene-state.mjs';const scene=new THREE.Scene();scene.add(new THREE.Mesh(new THREE.BoxGeometry(),new THREE.MeshBasicMaterial()));qpeoVisualState.threeRevision=Number(THREE.REVISION);qpeoVisualState.meshCount=inspectScene(scene,null,null).meshes;console.log('Three ready',typeof GLTFLoader);</script>";
            JSONArray files=new JSONArray().put(new JSONObject().put("path","index.html").put("data",Base64.encodeToString(html.getBytes("UTF-8"),Base64.NO_WRAP)));
            JSONObject opened=req("open",new JSONObject().put("files",files).put("entry","index.html").put("width",480).put("height",480).put("asset_root",root.getAbsolutePath()).put("assets",new JSONArray().put("texture.png")));
            assertFalse(opened.toString(),opened.has("error"));
            JSONObject before=observeUntil(0,0);
            Bitmap red=decode(before);int p=red.getPixel(300,300);red.recycle();assertTrue("Before should be rendered red",Color.red(p)>Color.green(p)+40);
            JSONObject tap=req("input",new JSONObject().put("action","tap").put("x",70).put("y",50));assertTrue(tap.toString(),tap.optBoolean("accepted"));
            JSONObject after=observeUntil(1,before.getLong("sequence"));Bitmap green=decode(after);p=green.getPixel(300,300);green.recycle();assertTrue("After input should be rendered green",Color.green(p)>Color.red(p)+40);
            assertTrue(after.getJSONArray("console").toString().contains("played"));
        }finally{req("close",new JSONObject());asset.delete();root.delete();a.finish();}
        assertEquals("closed",req("status",new JSONObject()).getString("phase"));
    }
    private Bitmap decode(JSONObject r)throws Exception{byte[] jpg=Base64.decode(r.getString("frame"),Base64.DEFAULT);Bitmap image=BitmapFactory.decodeByteArray(jpg,0,jpg.length);assertNotNull(image);return image;}
}
