package id.qpeo.local;

import android.app.ActivityManager;
import android.content.Context;
import android.os.*;
import org.json.JSONObject;

/** App-visible system pressure only. Thermal status is not a temperature in degrees. */
final class DevicePressure {
    static JSONObject read(Context c) throws Exception {
        ActivityManager.MemoryInfo m=new ActivityManager.MemoryInfo();
        c.getSystemService(ActivityManager.class).getMemoryInfo(m);
        StatFs disk=new StatFs(c.getFilesDir().getAbsolutePath());
        int level=-1;
        if(Build.VERSION.SDK_INT>=29){
            try{level=c.getSystemService(PowerManager.class).getCurrentThermalStatus();}
            catch(RuntimeException unavailable){level=-1;}
        }
        return new JSONObject().put("model",Build.MANUFACTURER+" "+Build.MODEL).put("android",Build.VERSION.RELEASE)
            .put("cores",Runtime.getRuntime().availableProcessors()).put("available",m.availMem>>20)
            .put("thermal_status",level).put("threshold_mb",m.threshold>>20)
            .put("total",m.totalMem>>20).put("low",m.lowMemory).put("free",disk.getAvailableBytes()>>20);
    }
}
