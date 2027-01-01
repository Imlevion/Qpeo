package id.qpeo.local;

import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;

/** Project-only preview policies shared with the emulator probes. */
public final class PreviewMedia {
    private PreviewMedia(){}
    public static boolean preferFrame(String html,boolean nativeView,boolean renderShortcut,boolean hasFrame){
        return hasFrame && (html==null || nativeView || renderShortcut);
    }
    public static AudioTrack output(){
        int channel=AudioFormat.CHANNEL_OUT_MONO;
        int encoding=AudioFormat.ENCODING_PCM_16BIT;
        int min=AudioTrack.getMinBufferSize(24000,channel,encoding);
        if(min<=0)throw new IllegalStateException("PCM playback unavailable");
        AudioTrack track=new AudioTrack(AudioManager.STREAM_MUSIC,24000,channel,encoding,
            Math.max(min,9600),AudioTrack.MODE_STREAM);
        if(track.getState()!=AudioTrack.STATE_INITIALIZED){
            track.release();throw new IllegalStateException("AudioTrack init failed");
        }
        return track;
    }
    // Never resize the WebGL backing buffer or override multi-canvas page layouts.
    public static final String FIT="(()=>{if(!window.__qpeoFit){const fit=()=>{"+
        "const cs=document.querySelectorAll('canvas');if(cs.length!==1)return null;"+
        "const c=cs[0];if(!c.width||!c.height)return null;const r=c.getBoundingClientRect();"+
        "const fills=r.width>=innerWidth*.95&&r.height>=innerHeight*.95;"+
        "if(fills||r.width>innerWidth+1||r.height>innerHeight+1||c.dataset.qpeoFit){"+
        "const k=Math.min(innerWidth/c.width,innerHeight/c.height);c.dataset.qpeoFit='1';"+
        "c.style.setProperty('width',c.width*k+'px','important');c.style.setProperty('height',c.height*k+'px','important');"+
        "c.style.display='block';c.style.margin='auto'}return [c.width,c.height]};"+
        "window.__qpeoFit=fit;addEventListener('resize',fit);"+
        "const observer=new MutationObserver(()=>{if(document.querySelector('canvas')){observer.disconnect();fit()}});"+
        "if(!document.querySelector('canvas')){observer.observe(document.body,{childList:true,subtree:true});setTimeout(()=>observer.disconnect(),15000)}"+
        "}return window.__qpeoFit()})()";
}
