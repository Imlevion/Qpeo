package id.qpeo.local;

import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.view.View;
import android.widget.*;

final class StudioStyle {
    static final int INK=0xff133e51, CREAM=0xfffffae9, MINT=0xffdbf4e9, GOLD=0xffffc548;
    static int dp(View v,int n){return Math.round(v.getResources().getDisplayMetrics().density*n);}
    static GradientDrawable paper(View v,int fill,int border,int radius){
        GradientDrawable d=new GradientDrawable();d.setColor(fill);d.setCornerRadius(dp(v,radius));
        if(border!=0)d.setStroke(dp(v,1),border);return d;
    }
    static void action(Button b,int color){
        b.setAllCaps(false);b.setTextSize(14);b.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        b.setMinWidth(0);b.setMinimumWidth(0);b.setMinHeight(dp(b,48));b.setMinimumHeight(dp(b,48));
        b.setPadding(dp(b,12),dp(b,9),dp(b,12),dp(b,9));
        b.setStateListAnimator(null);b.setElevation(0);
        b.setTextColor(new ColorStateList(new int[][]{{-android.R.attr.state_enabled},{}},new int[]{0xff82928c,color==INK?CREAM:INK}));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x33166967),paper(b,color,color==CREAM?0xffc4d4c8:0,15),null));
    }
}
