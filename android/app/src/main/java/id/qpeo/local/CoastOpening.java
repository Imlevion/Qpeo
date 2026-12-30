package id.qpeo.local;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.*;
import android.os.SystemClock;
import android.view.View;
import java.io.InputStream;
import java.io.IOException;

/** A banking paper glider flies past the same painted bay as the studio. */
final class CoastOpening extends View {
    private final Paint brush=new Paint(Paint.ANTI_ALIAS_FLAG|Paint.FILTER_BITMAP_FLAG);
    private final RectF bay=new RectF();
    private final Path shape=new Path(), trail=new Path(),wing=new Path(),near=new Path(),keel=new Path();
    private final PathMeasure route=new PathMeasure();
    private final float[] pos=new float[2], tangent=new float[2];
    private final int[] colors={0xff008ab1,0xff6cd7dd,0xffffefd1,0xff0395b0};
    private Bitmap art;
    private Shader sky,halo;
    private long start=-1,transition=-1;
    private boolean ready,started,skipped;
    private final Runnable play;
    final int paper;
    private final boolean night,dusk;
    private int w,h;
    private float u;
    CoastOpening(Context context,Runnable play){
        super(context);this.play=play;
        int hour=java.util.Calendar.getInstance().get(java.util.Calendar.HOUR_OF_DAY);
        night=hour>=19||hour<5;dusk=hour>=17&&hour<19;
        paper=night?0xff171d3f:dusk?0xffffdbc2:0xfffff6dc;
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        setClickable(true);setOnClickListener(v->{skipped=true;invalidate();});
        wing.moveTo(1f,0);wing.lineTo(-1.06f,-.6f);wing.lineTo(-.57f,.035f);wing.close();
        near.moveTo(1f,0);near.lineTo(-.45f,.14f);near.lineTo(-.88f,.69f);near.close();
        keel.moveTo(1f,0);keel.lineTo(-.57f,.035f);keel.lineTo(-.62f,.48f);keel.lineTo(-.45f,.14f);keel.close();
    }
    void loadArt(){
        try(InputStream in=getResources().getAssets().open("soltide.webp")){
            Bitmap bitmap=BitmapFactory.decodeStream(in);
            post(()->{if(isAttachedToWindow()){art=bitmap;invalidate();}});
        }catch(IOException ignored){}
    }
    void reset(){start=transition=-1;ready=started=skipped=false;setVisibility(VISIBLE);invalidate();}
    void reveal(){ready=true;invalidate();}
    private float ease(float v){v=Math.min(1,Math.max(0,v));return v*v*(3-2*v);}
    private float sin(double x){return (float)Math.sin(x);}
    @Override protected void onSizeChanged(int width,int height,int ow,int oh){
        w=width;h=height;u=Math.min(w,h);
        sky=new LinearGradient(0,0,0,h,colors,new float[]{0,.46f,.68f,1},Shader.TileMode.CLAMP);
        halo=new RadialGradient(0,0,u*.30f,0x99fff2bc,0x00fff2bc,Shader.TileMode.CLAMP);
        // A climb, a bank across the sun, then a level pass through the foreground.
        shape.reset();shape.moveTo(-.22f*w,.63f*h);
        shape.cubicTo(.32f*w,.69f*h,.18f*w,.295f*h,.61f*w,.31f*h);
        shape.cubicTo(.96f*w,.32f*h,.91f*w,.52f*h,.56f*w,.49f*h);
        shape.cubicTo(.28f*w,.47f*h,.42f*w,.295f*h,.73f*w,.36f*h);
        shape.cubicTo(.93f*w,.40f*h,1.02f*w,.51f*h,1.39f*w,.44f*h);
        route.setPath(shape,false);
    }
    private void fold(Canvas c,Path p,int fill){
        brush.setStyle(Paint.Style.FILL);brush.setColor(fill);c.drawPath(p,brush);
        brush.setStyle(Paint.Style.STROKE);brush.setStrokeJoin(Paint.Join.ROUND);brush.setStrokeWidth(.019f);brush.setColor(0xff42344a);c.drawPath(p,brush);
    }
    private void flight(Canvas c,float t){
        float p=Math.min(1,t/2.36f),dist=route.getLength()*(p*.82f+p*p*.18f);
        route.getPosTan(dist,pos,tangent);
        brush.setStyle(Paint.Style.STROKE);brush.setStrokeCap(Paint.Cap.ROUND);
        float spacing=u*.034f,fade=1-ease((t-2.10f)/.45f);
        for(int j=0;j<31;j++){
            float end=dist-j*spacing;if(end<=0)break;
            trail.reset();route.getSegment(Math.max(0,end-spacing*.5f),end,trail,true);
            brush.setColor(Color.argb((int)(205*fade*(1-j/31f)),255,254,226));brush.setStrokeWidth(u*.0042f);c.drawPath(trail,brush);
        }
        float size=u*(.066f+.047f*ease(p*3)+.087f*ease((p-.72f)*4));
        c.save();c.translate(pos[0],pos[1]);c.rotate((float)Math.toDegrees(Math.atan2(tangent[1],tangent[0])));
        c.scale(size,size*(.74f+.21f*sin(9*t)));
        fold(c,wing,0xfffff9df);fold(c,keel,0xff619eb5);fold(c,near,0xffffc143);
        brush.setColor(0xfffff9e1);brush.setStrokeWidth(.025f);c.drawLine(-.57f,.48f,-.2f,.29f,brush);
        c.restore();
    }
    private void coast(Canvas c,float t){
        brush.setStyle(Paint.Style.FILL);brush.setColor(Color.WHITE);brush.setShader(sky);c.drawRect(0,0,w,h,brush);brush.setShader(null);
        float m=ease(t/2.6f),span=Math.max(w,h*1.777f)*(1.13f-.082f*m);
        float x=(w-span)*(.055f+.301f*m),y=(h-span*.5625f)*.803f-.038f*h*m;
        bay.set(x,y,x+span,y+span*.5628f);
        if(art!=null)c.drawBitmap(art,null,bay,brush);
        if(night||dusk)c.drawColor(night?0xbb111540:0x58ff8555);
        float sx=.73f*w,sy=h*(.21f-.109f*m);
        c.save();c.translate(sx,sy);brush.setShader(halo);c.drawCircle(0,0,u*.30f,brush);brush.setShader(null);
        brush.setColor(night?0xffe1efff:0xfffff7cf);c.drawCircle(0,0,u*.055f,brush);c.restore();
        for(int j=0;j<34;j++){
            float a=sin(2.9f*t+j*5.87f),xx=w*((j*.2813f+t*.005f)%1),yy=y+span*.5625f*(.758f+(j*.057f)% .22f);
            if(a<=0)continue;
            brush.setColor(Color.argb((int)(210*a),255,253,204));c.drawOval(xx-u*.013f*a,yy,xx+u*.013f*a,yy+u*.003f,brush);
        }
        brush.setStrokeWidth(u*.0042f);brush.setStyle(Paint.Style.STROKE);brush.setColor(night?0xffc0d6eb:0xb0315261);
        for(int j=0;j<5;j++){
            float xx=w*((.07f+j*.087f+t*.042f)%1),yy=h*(.28f+.042f*sin(j*1.3f))-.045f*h*m;
            float s=u*(.012f+.002f*(j%3)),flap=s*(.38f+.35f*sin(t*5+j*1.7f));
            shape.reset();shape.moveTo(xx-s,yy-flap);shape.quadTo(xx-s*.35f,yy-s*.35f,xx,yy);
            shape.quadTo(xx+s*.35f,yy-s*.35f,xx+s,yy-flap);c.drawPath(shape,brush);
        }
    }
    @Override protected void onDraw(Canvas c){
        long clock=SystemClock.uptimeMillis();
        if(start<0)start=clock;
        boolean still=!ValueAnimator.areAnimatorsEnabled();
        float t=(clock-start)*.001f;
        if(ready&&!started&&(still||skipped||t>=2.12f)){
            started=true;transition=clock;post(play);
        }
        float k=started?ease((clock-transition)/(still?1f:skipped?260f:790f)):0;
        if(k>=1){post(()->setVisibility(GONE));return;}
        // Peel the postcard upward in a curved wave, revealing live animation underneath.
        float edge=h*(1.09f-1.24f*k),bend=h*.072f*sin(k*Math.PI);
        c.save();
        shape.reset();shape.moveTo(0,0);shape.lineTo(0,edge);
        shape.cubicTo(.37f*w,edge-2*bend,.62f*w,edge+1.2f*bend,w,edge-.48f*bend);
        shape.lineTo(w,0);shape.close();
        if(started){
            brush.setColor(0xffffc04b);brush.setStyle(Paint.Style.FILL);
            c.save();c.translate(0,u*.032f);c.drawPath(shape,brush);c.restore();
            brush.setColor(paper);c.save();c.translate(0,u*.023f);c.drawPath(shape,brush);c.restore();
            c.clipPath(shape);
        }
        coast(c,still?2.6f:t);if(!still&&t<2.6f)flight(c,t);
        c.restore();if(!still||started)postInvalidateOnAnimation();
    }
}
