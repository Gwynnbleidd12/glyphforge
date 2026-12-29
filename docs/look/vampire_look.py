"""Look study: a vampire knight before a castle on the lake. He casts no reflection; everything else does.
GPU study (moderngl, headless). Usage:
  python vampire_look.py still out.png [t] | portrait out.png [t] | video out.mp4 [seconds]
Technique study, not engine code. All shapes are procedural."""
import subprocess, sys, time, glob
import moderngl, numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H = 1600, 900
FONT = (glob.glob("assets/fonts/*Bold*.ttf") + glob.glob("/usr/share/fonts/**/DejaVuSansMono-Bold.ttf", recursive=True))[0]
# Each material speaks with its own characters. Rows go from sparse to dense, 8 choices per step.
VOCAB = {
    "stone":   ["........", ";:~-;:~-", "r/;v|r(x", "dbpqwuae", "QDO0dbpq", "MW#8B&Q$", "@#MW%&B8"],
    "leaf":    ["........", ",.'`,.'`", "oc;,oc;,", "oeocsoea", "Q8oSe8QO", "Q&8SQ@&8", "@&Q8@&Q8"],
    "wood":    ["........", "|'|:|!|;", "|l|i|!|l", "H|lNH|lI", "HNMHWNHM", "MNHWMNHW", "MWHNMWHN"],
    "cloth":   ["        ", "........", ":;:;:;:;", "=+=+=+=+", "xzxzxzxz", "X%X%X%X%", "#&#&#&#&"],
    "flesh":   ["........", ",;,;,;,;", "sczsczsc", "S5zS5zS5", "8B58B58B", "&8@&8@&8", "@@@@@@@@"],
    "ground":  ["        ", "   .  ' ", ". , . ' ", ",.;,.;,.", ";,:;,:;,", "::;;::;;", ";;::;;::"],
    "water":   ["        ", "   ,  . ", " , - ,  ", "- - -- -", "--~--~--", "~-~~-~~~", "~~~~~~~~"],
}
EXTRA = "()/\\~-_*o|v."
MATS = list(VOCAB)
CHARS = sorted(set("".join("".join(v) for v in VOCAB.values()) + EXTRA + " "))

COMMON = """
#version 330
uniform float T; uniform vec3 CP, CR, CU, CF; uniform float FOV; uniform vec3 HERO; uniform float HYAW; uniform vec3 MOOND;
const float WL=-0.10;
float h1(vec2 p){p=fract(p*vec2(123.34,456.21));p+=dot(p,p+45.32);return fract(p.x*p.y);}
float ns(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(h1(i),h1(i+vec2(1,0)),f.x),mix(h1(i+vec2(0,1)),h1(i+vec2(1,1)),f.x),f.y);}
float fbm(vec2 p){return .5*ns(p)+.27*ns(p*2.1+7.)+.15*ns(p*4.3+3.)+.08*ns(p*8.7);}
float lake(vec2 p){ // <0 inside the water
  vec2 q=(p-vec2(3.4,.1))/vec2(7.0,5.4); float a=(length(q)-1.)*4.2;
  vec2 r=(p-vec2(-6.5,5.6))/vec2(4.6,1.5); a=min(a,(length(r)-1.)*1.5);
  return a+1.1*(fbm(p*.75)-.5)+.25*(ns(p*2.6)-.5);}
float ground(vec2 p){float l=lake(p);return mix(-.75,.02+.22*(fbm(p*.45+3.)-.3)*smoothstep(0.,2.5,l),smoothstep(-.55,.03,l));}
"""

SDF = """
float box(vec3 p,vec3 b){vec3 q=abs(p)-b;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.);}
float cap(vec3 p,vec3 a,vec3 b,float r,float s){vec3 d=b-a;float k=clamp(dot(p-a,d)/dot(d,d),0.,1.);return length(p-a-k*d)-mix(r,s,k);}
float ell(vec3 p,vec3 r){float k=length(p/r);return (k-1.)*min(r.x,min(r.y,r.z));}
float smin(float a,float b,float k){float h=max(k-abs(a-b),0.)/k;return min(a,b)-h*h*k*.25;}
float tower(vec3 p,vec3 c,float r,float h,float k){vec3 q=p-c; float a=length(q.xz); float d=max(a-r+.03*q.y*.1,q.y-h); d=min(d,max(a-r*1.22,abs(q.y-h+.18)-.22));
  float an=atan(q.x,q.z); d=max(d,-max(max(-(a-r*.8),h-.12-q.y),.0+.25-abs(fract(an*1.27)-.5)*1.)); float t=(q.y-h)/k; d=min(d,max((a-r*1.12*(1.-t))*.45,h-q.y)); return d;}
float ruin(vec3 p){ // the castle: keep, four towers, curtain wall, gate
  p-=vec3(3.4,.1,-8.2); float bb=box(p-vec3(0,5.,0),vec3(6.6,6.4,2.6)); if(bb>1.2)return bb;
  float d=box(p-vec3(0,1.5,.2),vec3(5.4,1.7,.55)); float cr=step(.5,fract(p.x*1.15)); d=min(d,box(p-vec3(0,3.3,.45),vec3(5.4,.12+.24*cr,.3)));
  d=min(d,box(p-vec3(.5,3.1,-1.),vec3(1.7,3.2,1.))); d=min(d,max(box(p-vec3(.5,7.1,-1.),vec3(1.7,1.6,1.)),(abs(p.x-.5)*1.+ (p.y-7.9))*.7));
  d=min(d,tower(p,vec3(-5.2,0,.2),.95,4.7,2.3)); d=min(d,tower(p,vec3(5.2,0,.2),1.05,4.1,2.0)); d=min(d,tower(p,vec3(-1.7,0,-.9),.72,7.4,2.7)); d=min(d,tower(p,vec3(2.9,0,-1.),.60,8.6,2.9));
  vec2 q=vec2(abs(p.x-.2),p.y); float g=min(max(length(q-vec2(-.55,1.15))-1.35,-(q.y-1.15)),max(q.x-.8,q.y-1.16)); d=max(d,-max(g,abs(p.z-1.)-.9)); return d;}
float lit(vec3 p){ // windows and gate that burn
  p-=vec3(3.4,.1,-8.2); vec2 q=vec2(abs(p.x-.2),p.y); float g=min(max(length(q-vec2(-.55,1.15))-1.35,-(q.y-1.15)),max(q.x-.8,q.y-1.16)); if(g<0.&&p.z<.62)return 1.;
  vec2 w=vec2(abs(p.x-.5)-.62,p.y-5.2); if(max(abs(w.x)-.17,abs(w.y)-.62)<0.&&p.z>-.6)return 1.; if(length(vec2(p.x-.5,p.y-7.1))<.42)return 1.;
  if(max(abs(p.x+1.7)-.13,abs(p.y-6.1)-.36)<0.||max(abs(p.x-2.9)-.12,abs(p.y-7.2)-.36)<0.||max(abs(p.x+5.2)-.14,abs(p.y-3.5)-.34)<0.||max(abs(p.x-5.2)-.14,abs(p.y-2.8)-.34)<0.)return 1.; return 0.;}
float rocks(vec3 p){float d=1e3;
  d=min(d,ell(p-vec3(-3.6,.05,4.0),vec3(.75,.55,.55))); d=min(d,ell(p-vec3(-4.4,.05,3.5),vec3(.45,.34,.4)));
  d=min(d,ell(p-vec3(8.6,.1,.6),vec3(.8,.6,.6))); d=min(d,ell(p-vec3(3.4,-.12,4.4),vec3(.42,.30,.36)));
  d=min(d,cap(p,vec3(-3.6,0,-1.9),vec3(-3.45,1.9,-2.),.42,.27)); d=min(d,cap(p,vec3(-8.6,0,1.1),vec3(-8.5,1.5,1.1),.36,.28));
  return d-.08*ns(p.xz*4.+p.y*3.);}
float trunk(vec3 p){vec3 q=p-vec3(-6.4,0.,-.6);
  float d=cap(q,vec3(0),vec3(.18,1.3,0),.26,.17); d=min(d,cap(q,vec3(.18,1.3,0),vec3(-.35,2.5,.1),.16,.09));
  d=min(d,cap(q,vec3(.18,1.3,0),vec3(.95,2.35,-.1),.13,.06)); d=min(d,cap(q,vec3(-.35,2.5,.1),vec3(-1.05,3.0,.1),.08,.03)); return d;}
float leaf(vec3 p){vec3 q=p-vec3(-6.4,0.,-.6); q.x+=.03*sin(T*1.3+q.y);
  float d=length(q-vec3(-.55,3.,.1))-.85; d=smin(d,length(q-vec3(.75,2.85,-.1))-.8,.4); d=smin(d,length(q-vec3(.05,3.55,0))-.75,.4);
  for(int i=0;i<4;i++){vec3 c=i==0?vec3(-9.2,0,-4.2):i==1?vec3(-7.6,0,-5.6):i==2?vec3(11.4,0,-4.6):vec3(-6.4,0,-6.6); vec3 r=p-c; r.x+=.02*sin(T+float(i)+r.y);
    float k=fract(r.y*1.25); d=min(d,max((length(r.xz)-(.95-.27*r.y)*(.62+.45*(1.-k)))*.55,max(r.y-3.4,.35-r.y)));}
  d=min(d,ell(p-vec3(9.6,.25,-1.9),vec3(.8,.6,.5)));
  return d-.20*(ns(p.xy*3.6+p.z*2.)-.4);}
vec2 drowned(vec3 p){ // creature wading in, half under water
  p-=vec3(5.4+.06*sin(T*.9),-.55+.03*sin(T*1.7),1.9); float c=cos(1.15),s=sin(1.15); p.xz=mat2(c,-s,s,c)*p.xz;
  float a=.10*sin(T*1.6); float d=cap(p,vec3(0,.2,0),vec3(0,1.15,.14),.22,.30); d=smin(d,ell(p-vec3(0,1.62,.34),vec3(.19,.23,.22)),.12);
  vec3 q=vec3(abs(p.x),p.yz); d=smin(d,cap(q,vec3(.32,1.28,.12),vec3(.66,.92,.36+a),.10,.075),.08); d=min(d,cap(q,vec3(.66,.92,.36+a),vec3(.54,.68,.92+a),.07,.05));
  d=min(d,cap(q,vec3(.54,.68,.92+a),vec3(.50,.60,1.16+a),.05,.012)); d=min(d,cap(q,vec3(.5,.7,.9+a),vec3(.40,.64,1.13+a),.035,.01));
  float r=cap(p,vec3(0,1.3,-.16),vec3(0,.6,-.24),.10,.05); d=min(d,r); d+=.012*sin(p.y*40.);
  float e=length(q-vec3(.075,1.66,.53))-.042; return e<d?vec2(e,6.):vec2(d,5.);}
vec2 un(vec2 a,vec2 b){return a.x<b.x?a:b;}
vec2 heroM(vec3 w){ // 10 cape  11 armor  12 cape lining  13 red glow  14 blade  15 gold
  vec3 p=(w-HERO)/1.3; float c=cos(HYAW),s=sin(HYAW); p.xz=mat2(c,-s,s,c)*p.xz; float br=.010*sin(T*1.5); vec3 a=vec3(abs(p.x),p.yz);
  // body: narrow waist, plated legs in a wide stance
  float b=cap(p,vec3(0,.78,0),vec3(0,1.14+br,.01),.125,.20); b=min(b,cap(a,vec3(.10,.78,0),vec3(.17,.42,.05),.095,.075)); b=min(b,cap(a,vec3(.17,.42,.05),vec3(.20,.05,0),.075,.062));
  b=min(b,ell(a-vec3(.20,.035,.07),vec3(.065,.05,.14))); b=min(b,ell(a-vec3(.17,.43,.09),vec3(.075,.085,.06))); b=min(b,box(p-vec3(0,.70,.0),vec3(.17-.35*(p.y-.7),.10,.12))-.02);
  // layered pauldrons with one swept spike each
  b=min(b,ell(a-vec3(.29,1.17+br,0),vec3(.155,.095,.14))); b=min(b,ell(a-vec3(.335,1.08+br,0),vec3(.13,.07,.12))); b=min(b,cap(a,vec3(.36,1.22+br,-.02),vec3(.56,1.42+br,-.06),.045,.004));
  // helm: long, closed, with a broken crown
  b=min(b,cap(p,vec3(0,1.42+br,.0),vec3(0,1.56+br,-.015),.105,.115)); b=min(b,cap(p,vec3(0,1.36+br,.10),vec3(0,1.50+br,.115),.012,.03));
  float g=1e3; for(int i=0;i<6;i++){float an=-1.9+.76*float(i); vec3 k=vec3(sin(an)*.115,1.63+br,cos(an)*.115-.015); float h=i==4?.05:(i==2||i==3?.20:.14); g=min(g,cap(p,k,k+vec3(sin(an)*.03,h,cos(an)*.03),.020,.004));}
  vec3 sh=vec3(.31,1.06+br,.03),el=vec3(.49,.86,.12),ha=vec3(.60,.98,.34); b=min(b,cap(p,sh,el,.07,.06)); b=min(b,cap(p,el,ha,.06,.05)); vec3 hl=vec3(-.46,.68,.10); b=min(b,cap(p,vec3(-.31,1.06+br,.03),vec3(-.44,.88,-.02),.07,.055)); b=min(b,cap(p,vec3(-.44,.88,-.02),hl,.055,.045));
  vec2 d=vec2(b,11.); d=un(d,vec2(g,15.)); d=un(d,vec2(box(p-vec3(0,1.505+br,.115),vec3(.078,.012,.03)),13.)); d=un(d,vec2(length(p-vec3(0,1.12+br,.195))-.032,13.));
  // sword: long blade, crossguard, a line of characters burning along it
  vec3 di=normalize(vec3(.62,.80,.02)); vec3 q=p-ha; float u=dot(q,di); vec3 sd=normalize(cross(di,vec3(0,0,1))); vec2 cs=vec2(dot(q,sd),q.z-di.z*u);
  float bl=max(abs(cs.x)*.93+abs(cs.y)*2.2-.062*(1.-smoothstep(1.15,1.52,u)),max(.12-u,u-1.52))*.45; d=un(d,vec2(bl,14.)); d=un(d,vec2(min(cap(p,ha+di*.12-sd*.17+di*.03,ha+di*.12+sd*.17+di*.03,.022,.022),cap(p,ha-di*.16,ha+di*.1,.022,.022)),15.)); d=un(d,vec2(length(q+di*.18)-.035,13.));
  // cape: high split collar, long torn tail dragged by the wind
  float wind=.16*(1.2-p.y)*(1.+.35*sin(T*1.7+p.y*3.)); vec3 k=p; k.x+=wind*.7; k.z+=wind*.55; float at=atan(k.x,-k.z); float wd=.20+.30*pow(clamp((1.2-p.y)/1.2,0.,1.),1.2);
  float fo=.030*sin(at*8.+p.y*2.5+T*.8)*smoothstep(1.2,.6,p.y); float shell=abs(length(k.xz*vec2(.92,1.1)+vec2(0,.02))-wd-fo)-.014; float torn=.03+.16*abs(sin(at*5.3+1.))*abs(sin(at*2.1));
  float cp=max(max(shell,max(p.y-1.22-br,torn-p.y)),k.z-.02+.10*(1.2-p.y))*.62; float co=max(max(abs(length(p.xz*vec2(.9,1.))-.15-.42*(p.y-1.2))-.013,max(1.18-p.y,p.y-1.50+.5*max(p.z+.12,0.))),p.z-.02)*.7;
  cp=min(cp,co); float inner=step(length(k.xz*vec2(.92,1.1)+vec2(0,.02)),wd+fo); d=un(d,vec2(cp,inner>.5?12.:10.)); d.x*=1.3; return d;}
vec2 map(vec3 p){vec2 d=vec2(p.y-ground(p.xz),1.); d.x*=.75; d=un(d,vec2(ruin(p),2.)); d=un(d,vec2(rocks(p),2.5)); d=un(d,vec2(trunk(p),3.)); d=un(d,vec2(leaf(p)*.8,4.)); return un(d,drowned(p));}
vec3 lamp(){float c=cos(HYAW),s=sin(HYAW); vec3 l=vec3(1.02,1.55,.36); l.xz=vec2(c*l.x+s*l.z,-s*l.x+c*l.z); return HERO+l*1.25;}
vec2 march(vec3 o,vec3 d,float t,float m,int n,bool hero){float id=0.; for(int i=0;i<n;i++){vec2 h=hero?heroM(o+d*t):map(o+d*t); if(h.x<.004+.0012*t){id=h.y;break;} t+=h.x*.9; if(t>m)break;} return vec2(t,id);}
vec3 nrm(vec3 p,bool hero){vec2 e=vec2(.02,0); if(hero){e.x=.01; return normalize(vec3(heroM(p+e.xyy).x-heroM(p-e.xyy).x,heroM(p+e.yxy).x-heroM(p-e.yxy).x,heroM(p+e.yyx).x-heroM(p-e.yyx).x));}
  return normalize(vec3(map(p+e.xyy).x-map(p-e.xyy).x,map(p+e.yxy).x-map(p-e.yxy).x,map(p+e.yyx).x-map(p-e.yyx).x));}
const vec3 MOONC=vec3(.72,.80,1.); const vec3 KEY=vec3(-.52,.68,.52);
// returns luma; col = hue; mat = vocabulary row
float shade(vec3 p,vec3 rd,float id,out vec3 col,out float mat){
  bool he=id>9.; vec3 n=nrm(p,he); float key=max(dot(n,normalize(KEY)),0.); float rim=pow(1.-max(-dot(n,rd),0.),2.5);
  vec3 lv=lamp()-p; float la=.75/(1.+1.5*dot(lv,lv))*(.35+.65*max(dot(n,normalize(lv)),0.))*(.94+.06*sin(T*11.)); float l=0.;
  if(id<1.5){mat=5.;col=vec3(.30,.40,.38);l=.20+.12*fbm(p.xz*3.);}
  else if(id<3.){mat=0.;col=vec3(.66,.66,.78); l=.16+.80*key+.10*rim; if(id<2.2&&lit(p)>.5){col=vec3(1.,.30,.16);return .80+.2*sin(T*7.+p.x*3.)*ns(vec2(T*3.,p.x));} if(id<2.2){vec2 b=vec2(p.x+p.z*.3,p.y); float r=floor(b.y*3.2); float mo=max(step(.43,abs(fract(b.y*3.2)-.5)),step(.455,abs(fract(b.x*1.7+.5*mod(r,2.))-.5))); l*=mix(.78+.4*h1(vec2(floor(b.x*1.7+.5*mod(r,2.)),r)),.32,mo);} else {col=vec3(.74,.66,.68);l*=.75+.5*fbm(p.xz*4.+p.y*4.);} 
    float moss=smoothstep(.52,.72,fbm(p.xz*1.8+p.y))*step(p.y,2.2); col=mix(col,vec3(.36,.62,.46),moss*.8);}
  else if(id<3.5){mat=2.;col=vec3(.62,.46,.56);l=.22+.6*key+.15*rim;}
  else if(id<4.5){mat=1.;col=mix(vec3(.24,.52,.44),vec3(.42,.72,.50),key); if(p.x<-6.5||p.x>9.4||p.z<-5.)col=vec3(.24,.44,.46); else if(p.y>2.)col=mix(vec3(.66,.22,.16),vec3(.95,.50,.22),key*.8+.3*ns(p.xy*3.)); l=(.16+.66*key+.12*rim)*(.6+.75*ns(p.xy*7.+p.z*5.));}
  else if(id<5.5){mat=4.;col=vec3(.50,.74,.66);l=.24+.58*key+.45*rim;}
  else if(id<6.5){mat=4.;col=vec3(1.,.86,.30);return 1.;}
  else if(id<10.5){mat=3.;col=vec3(.76,.07,.15);l=.22+.74*key+.50*rim;}
  else if(id<11.5){mat=3.;col=mix(vec3(.50,.52,.66),vec3(.92,.94,1.),key);vec3 hv=normalize(normalize(KEY)-rd);l=.20+.55*key+.55*rim+.7*pow(max(dot(n,hv),0.),26.);}
  else if(id<12.5){mat=3.;col=vec3(.95,.10,.14);l=.14+.50*key+.25*rim;}
  else if(id<13.5){mat=3.;col=vec3(1.,.16,.14);return 1.;}
  else if(id<14.5){mat=3.;vec3 q=(p-HERO)/1.3; float hc=cos(HYAW),hs=sin(HYAW); q.xz=mat2(hc,-hs,hs,hc)*q.xz; q-=vec3(.60,.98,.34); vec3 di=normalize(vec3(.62,.80,.02)); float bu=dot(q,di); float off=abs(dot(q,normalize(cross(di,vec3(0,0,1))))); col=vec3(.80,.87,1.);l=.50+.45*key+.35*rim; if(off<.019&&bu<1.28&&fract(bu*5.2)>.34){col=vec3(1.,.14,.13);l=1.;}}
  else {mat=3.;col=vec3(.95,.70,.32);l=.45+.6*key+.3*rim;}
  col=mix(col*mix(vec3(1.),MOONC,.35),he?col*vec3(1.1,.8,.6):vec3(1.,.20,.18)*(.5+col*.7),clamp(la*1.1,0.,.75)); return clamp(l*.86+la*(he?.22:.8),0.,1.);}
float rings(vec2 p){float r=length(p-HERO.xz),q=length(p-vec2(5.4,1.9)); return sin(r*5.2-T*3.2)*exp(-r*.42)*smoothstep(.2,.7,r)+.8*sin(q*6.-T*3.6)*exp(-q*.6);}
"""

CELL_FS = COMMON + SDF + """
uniform vec2 GRID; uniform vec2 RES; uniform int FINE; in vec2 uv; layout(location=0) out vec4 A; layout(location=1) out vec4 B;
// A = color*level, luma    B = material, code (special glyph or -1), depth, variation
void main(){
  vec2 c=(floor(uv*GRID)+.5)/GRID*2.-1.; vec3 rd=normalize(CF+c.x*FOV*RES.x/RES.y*CR+c.y*FOV*CU); vec3 col=vec3(0); float mat=0.,l=0.,code=-1.,t; B=vec4(0,-1,60,0); A=vec4(0);
  float tw=(WL-CP.y)/rd.y; if(tw<0.)tw=1e3; bool inlake;
  if(FINE==1){ vec3 oc=CP-HERO-vec3(0,1.4,0); float b=dot(oc,rd),q=dot(oc,oc)-7.; vec2 h=vec2(99,0);
      if(b*b-q>0.){h=march(CP,rd,max(-b-2.6,0.),-b+2.7,110,true); if(h.y>0.&&h.x<tw){vec2 s=march(CP,rd,max(h.x-3.,0.),h.x,40,false); if(s.y<1.6||s.x>=h.x-.02){vec3 p=CP+rd*h.x;l=shade(p,rd,h.y,col,mat);A=vec4(col,l);B=vec4(mat,-1,h.x,h1(floor(uv*GRID)));}return;}}
      return;}
  vec2 h=march(CP,rd,2.,40.,130,false); t=h.x; vec3 p=CP+rd*min(t,tw); inlake=tw<t&&tw<40.;
  if(inlake){ // --- water: mirror first, then its own surface marks
    float d=rings(p.xz); vec2 g=vec2(rings(p.xz+vec2(.05,0))-d,rings(p.xz+vec2(0,.05))-d)/.05;
    vec2 wv=.030*vec2(sin(p.z*7.+T*1.9+p.x*1.3),cos(p.x*5.-T*1.3)); vec3 r=normalize(vec3(rd.x+wv.x-.012*g.x,-rd.y,rd.z+wv.y*.5-.012*g.y));
    vec2 m=march(p,r,.05,24.,90,false); float mt; mat=6.; float deep=smoothstep(.1,-1.2,lake(p.xz));
    l=.17+.20*fbm(p.xz*vec2(.9,2.6)+vec2(T*.12,0)); col=vec3(.34,.44,.66);
    if(m.y>1.6){vec3 k=p+r*m.x; float q=shade(k,r,m.y,col,mt); l=q*.66; mat=mt; col=mix(col,vec3(.42,.50,.78),.38); if(h1(floor(uv*GRID)+floor(T*3.)*.0)<.30){l*=.45;mat=6.;}}
    else {r=normalize(vec3(rd.x+wv.x*.30-.004*g.x,-rd.y,rd.z+wv.y*.2-.004*g.y)); float mo=dot(r,MOOND); if(mo>.9958){vec3 a=normalize(cross(MOOND,vec3(0,1,0))),bb=cross(a,MOOND); vec2 mu=vec2(dot(r,a),dot(r,bb))*11.; col=vec3(.93,.95,1.);l=.98-.42*smoothstep(.42,.72,fbm(mu*3.+5.));mat=0.;}
          else l+=.45*smoothstep(.988,.9958,mo);}
    float s=length(g); if(s>1.1&&mat>5.5){vec3 G=vec3(g.x,0,g.y); vec2 e=normalize(vec2(dot(G,CR),dot(G,CU)*1.3)+1e-5); float an=abs(e.x); // ring crests become ( ) / \\ ~
      if(d>.12){code=an>.90?(e.x>0.?1.:0.):an>.45?(e.x*e.y>0.?3.:2.):4.; l=min(.30+.18*s,.85); col=vec3(.62,.74,.95);}}
    float sh=lake(p.xz); if(sh>-.16&&mat>5.5&&code<0.){code=ns(p.xz*5.+T*.3)>.45?5.:4.; l=.42; col=vec3(.34,.56,.72);} // shoreline
    vec3 lv=lamp()-p; float la=.55/(1.+1.6*dot(lv,lv)); col=mix(col,vec3(1.,.20,.18),clamp(la,0.,.6)); l+=.5*la*step(5.5,mat); t=tw;}
  else if(h.y>0.) l=shade(p,rd,h.y,col,mat);
  else {float e=rd.y+.055+.02*ns(rd.xz*9.); l=.34*exp(-abs(e)*16.); col=vec3(.80,.16,.20); if(h1(floor(uv*GRID))>.991){l=.30+.5*h1(floor(uv*GRID)+3.);col=vec3(.70,.76,1.);code=11.;} mat=5.; h.y=9.; t=12.;}
  float fog=smoothstep(14.,34.,t); l*=1.-.6*fog; col=mix(col,vec3(.30,.38,.62),.55*fog);
  vec2 wc=mat<4.5?floor((p.xy+p.z*vec2(.37,.11))*7.):floor(p.xz*6.); // letters are pinned to the world, so they do not swim
  A=vec4(col,clamp(l,0.,1.)); B=vec4(mat+(inlake?10.:0.),code,h.y>0.||inlake?t:60.,h1(wc));}
"""
QUAD_VS = "#version 330\nin vec2 p; out vec2 uv; void main(){uv=p*.5+.5;gl_Position=vec4(p,0,1);}"
GLYPH_FS = """#version 330
uniform sampler2D A,B,FA,FB; uniform sampler2DArray ATLAS; uniform isampler2D VOC; uniform vec2 GRID,FGRID; uniform vec3 BG; uniform float ZN,ZF; uniform int XT[12]; in vec2 uv; out vec4 o;
vec3 put(sampler2D a,sampler2D b,vec2 g,inout float z,out float hit){vec2 u=vec2(uv.x,uv.y)*g; ivec2 c=ivec2(floor(u)); vec4 P=texelFetch(a,c,0),Q=texelFetch(b,c,0); vec2 f=fract(u); f.y=1.-f.y; z=Q.z; hit=P.a; if(P.a<.012)return vec3(0); float m=mod(Q.x,10.);
  int s=int(clamp(P.a*6.99,0.,6.)); int gl=Q.y>=0.?XT[int(Q.y+.5)]:texelFetch(VOC,ivec2(int(Q.w*7.99),int(m+.5)*7+s),0).r;
  float k=texture(ATLAS,vec3(f,float(gl))).r; return P.rgb*(.30+.85*smoothstep(.05,.85,P.a))*k;}
void main(){float z,h,z2,h2; vec3 c=put(A,B,GRID,z,h); vec3 f=put(FA,FB,FGRID,z2,h2); if(h2>0.){c=f;z=z2-.05;}
  o=vec4(BG+c,1); gl_FragDepth=clamp((z-ZN)/(ZF-ZN),0.,1.);}"""
BLADE_VS = COMMON + """
uniform vec2 RES; uniform float ZN,ZF; uniform int MIRROR; in vec2 q; in vec4 i; out vec3 col; out float vy; out vec2 suv; out float isw;
vec3 pj(vec3 w){vec3 d=w-CP; float z=dot(d,CF); return vec3(dot(d,CR)/(z*FOV*RES.x/RES.y),dot(d,CU)/(z*FOV),z);}
void main(){ vec2 g=i.xy; float sh=lake(g); float y=ground(g); float ht=(.16+.20*i.z)*(.7+.6*fbm(g*.8))*smoothstep(-.02,.22,sh)*1.2;
  float gust=fbm(g*.35+vec2(-T*.55,T*.12)); float lean=(i.w-.5)*.9+.75*(gust-.42)+.10*sin(T*2.3+g.x*2.+i.z*6.);
  vec2 dh=g-HERO.xz; float near=exp(-dot(dh,dh)*3.); vec3 b=vec3(g.x,y,g.y); vec3 t=b+vec3((lean+near*sign(dh.x))*ht,ht*(1.-.55*near),.12*ht);
  if(MIRROR==1){b.y=2.*WL-b.y;t.y=2.*WL-t.y;t.x+=.03*sin(T*3.+g.y*9.);}
  vec3 B0=pj(b),T0=pj(t); vec2 e=(T0.xy-B0.xy)*RES; vec2 nn=normalize(vec2(-e.y,e.x)+1e-5); float w=max(11./B0.z,.85);
  vec2 s=mix(B0.xy,T0.xy,q.y)+nn*q.x*w*2./RES; vec3 lv=HERO+vec3(.6,1.2,.2)-b; float la=.8/(1.+1.2*dot(lv,lv));
  float dist=length(b-CP); float patch_=fbm(g*.5+11.); col=mix(vec3(.07,.27,.19),vec3(.22,.60,.34),clamp(i.z*.55+.75*(patch_-.25)+.55*(gust-.4),0.,1.)); col=mix(col,vec3(.42,.12,.18),smoothstep(.60,.68,fbm(g*.6+31.))*.75);
  col=col*mix(.95,.50,smoothstep(9.,22.,dist))+vec3(1.,.12,.14)*la*.55*(.35+col); vy=q.y; isw=float(MIRROR);
  float z=B0.z/ max(dot(normalize(b-CP),CF),.1); gl_Position=vec4(s,clamp((z-.12-ZN)/(ZF-ZN),0.,1.)*2.-1.,1.); if(MIRROR==1)gl_Position.z=-1.; suv=s*.5+.5; if(sh<.03||B0.z<1.6||(MIRROR==1&&sh>.9))gl_Position=vec4(9,9,9,1);}"""
BLADE_FS = """#version 330
uniform sampler2D B,FA; uniform vec2 GRID,FGRID; in vec3 col; in float vy,isw; in vec2 suv; out vec4 o;
void main(){ if(isw>.5){if(texelFetch(B,ivec2(suv*GRID),0).x<9.5||texelFetch(FA,ivec2(suv*FGRID),0).a>0.)discard; o=vec4(col*vec3(.45,.55,.75),.8);} else o=vec4(col*(.55+.6*vy),1.);}"""
STAR_VS = COMMON + """
uniform vec2 RES; uniform float ZN,ZF; in vec2 q; in vec4 i; out vec2 f; out vec3 col; flat out int gl; uniform int XT[12];
void main(){ vec3 w; float px; f=vec2(q.x+.5,1.-q.y);
  if(i.w<2.){float gust=fbm(i.xy*.35+vec2(-T*.55,T*.12)); w=vec3(i.x+.12*(gust-.4),ground(i.xy)+.20+.12*i.z,i.y); gl=i.w<1.?XT[7]:XT[8]; col=fract(i.z*7.)<.22?vec3(.95,.20,.26):vec3(.80,.86,.92); px=120.; if(lake(i.xy)<.25||fbm(i.xy*.7+20.)<.44)px=0.;}
  else {float a=T*.45+i.z*40.; w=vec3(3.4+(2.5+3.*i.z)*sin(a),6.2+2.4*fract(i.z*9.)+.4*sin(a*3.),-7.+2.*cos(a)); gl=XT[10]; col=vec3(.72,.62,.90); px=170.*(.75+.35*sin(T*14.+i.z*60.));}
  vec3 d=w-CP; float z=dot(d,CF); vec2 s=vec2(dot(d,CR)/(z*FOV*RES.x/RES.y),dot(d,CU)/(z*FOV)); float h=px/z; s+=(q-vec2(0,.5))*vec2(h*.58,h)*2./RES;
  gl_Position=z<1.6?vec4(9,9,9,1):vec4(s,clamp((length(d)-.3-ZN)/(ZF-ZN),0.,1.)*2.-1.,1.);}"""
STAR_FS = "#version 330\nuniform sampler2DArray ATLAS; in vec2 f; in vec3 col; flat in int gl; out vec4 o; void main(){float k=texture(ATLAS,vec3(f,float(gl))).r; if(k<.35)discard; o=vec4(col*k,1.);}"
POST_FS = """#version 330
uniform sampler2D S; uniform vec2 RES; in vec2 uv; out vec4 o; void main(){vec3 c=texture(S,uv).rgb,b=vec3(0); float w=0.; for(int x=-4;x<=4;x++)for(int y=-4;y<=4;y++){float g=exp(-float(x*x+y*y)/9.); vec3 s=texture(S,uv+vec2(x,y)*2.2/RES).rgb; b+=s*max(max(s.r,s.g),s.b)*g; w+=g;}
 c+=.55*b/w; vec2 v=uv-.5; o=vec4(c*(1.-.75*dot(v,v)),1.);}"""


class Look:
    def __init__(s, cell=(6, 10), fine=(4, 7), size=(W, H)):
        s.ctx = moderngl.create_context(standalone=True, backend="egl") if sys.platform != "win32" else moderngl.create_context(standalone=True)
        c = s.ctx; s.size = size; s.grid = (size[0] // cell[0], size[1] // cell[1]); s.fgrid = (size[0] // fine[0], size[1] // fine[1])
        gw, gh = 32, 56; f = ImageFont.truetype(FONT, 50); layers = []
        for ch in CHARS:
            im = Image.new("L", (gw, gh)); ImageDraw.Draw(im).text((gw / 2, gh / 2 - 2), ch, 255, font=f, anchor="mm" if ch in "~-*o+=" else "mm"); layers.append(np.asarray(im))
        s.atlas = c.texture_array((gw, gh, len(CHARS)), 1, np.stack(layers).tobytes()); s.atlas.repeat_x = s.atlas.repeat_y = False; s.atlas.build_mipmaps(); s.atlas.filter = (moderngl.LINEAR_MIPMAP_LINEAR, moderngl.LINEAR)
        ix = {ch: i for i, ch in enumerate(CHARS)}; voc = np.array([[ix[ch] for ch in row] for m in MATS for row in VOCAB[m]], np.int32)
        s.voc = c.texture((8, len(voc)), 1, voc.tobytes(), dtype="i4"); s.voc.filter = (moderngl.NEAREST, moderngl.NEAREST); s.xt = [ix[ch] for ch in EXTRA]
        def fbo(g, n=2):
            t = [c.texture(g, 4, dtype="f4") for _ in range(n)]
            for k in t: k.filter = (moderngl.NEAREST, moderngl.NEAREST)
            return t, c.framebuffer(t)
        s.ct, s.cf = fbo(s.grid); s.ft, s.ff = fbo(s.fgrid)
        s.st = c.texture(size, 4, dtype="f2"); s.st.repeat_x = s.st.repeat_y = False; s.sf = c.framebuffer([c.renderbuffer(size, 4, samples=4, dtype="f2")], c.depth_renderbuffer(size, samples=4)); s.rf = c.framebuffer([s.st]); s.ot = c.texture(size, 3); s.of = c.framebuffer([s.ot])
        s.p = {k: c.program(vertex_shader=v, fragment_shader=f) for k, v, f in (("cell", QUAD_VS, CELL_FS), ("glyph", QUAD_VS, GLYPH_FS), ("blade", BLADE_VS, BLADE_FS), ("star", STAR_VS, STAR_FS), ("post", QUAD_VS, POST_FS))}
        quad = c.buffer(np.array([-1, -1, 1, -1, -1, 1, 1, 1], "f4")); s.v = {k: c.vertex_array(s.p[k], [(quad, "2f", "p")]) for k in ("cell", "glyph", "post")}
        r = np.random.default_rng(4); n = 70000; g = np.stack([r.uniform(-13, 13, n), r.uniform(-9.5, 7.6, n) , r.random(n), r.random(n)], 1).astype("f4"); g = g[np.argsort(g[:, 1])]
        q = c.buffer(np.array([-.5, 0, .5, 0, -.5, 1, .5, 1], "f4")); s.v["blade"] = c.vertex_array(s.p["blade"], [(q, "2f", "q"), (c.buffer(g), "4f/i", "i")]); s.nb = n
        m = 1500; f = np.stack([r.uniform(-12, 12, m), r.uniform(-8, 7, m), r.random(m), np.where(np.arange(m) < 26, 3, r.integers(0, 2, m))], 1).astype("f4")
        s.v["star"] = c.vertex_array(s.p["star"], [(q, "2f", "q"), (c.buffer(f), "4f/i", "i")]); s.ns = m

    def u(s, k, **kw):
        for a, v in kw.items():
            if a in s.p[k]: s.p[k][a].value = v[:s.p[k][a].array_length] if a == "XT" else v   # drivers trim unused array slots

    def frame(s, t, portrait=False):
        c = s.ctx; hero = np.array((-.9, -.13, 3.5)); yaw = 2.45
        cp, at, fov = np.array((-.2 + .25 * np.sin(t * .25), 4.7, 12.2)), np.array((1.3, 2.45, -1.2)), .435
        if portrait: yaw = -.10; cp, at, fov = hero + (1.1 + .1 * np.sin(t * .3), 1.9, 4.4), hero + (.55, 1.62, 0), .36
        f = at - cp; f /= np.linalg.norm(f); r = np.cross(f, (0, 1, 0)); r /= np.linalg.norm(r); up = np.cross(r, f)
        d = f + .66 * fov * s.size[0] / s.size[1] * r - .70 * fov * up; d /= np.linalg.norm(d); moon = (d[0], -d[1], d[2])       # place the mirrored moon on the lake
        cam = dict(T=float(t), CP=tuple(cp), CR=tuple(r), CU=tuple(up), CF=tuple(f), FOV=fov, HERO=tuple(hero), HYAW=yaw, MOOND=tuple(float(x) for x in moon), RES=tuple(map(float, s.size)), ZN=2., ZF=62.)
        g, fg = tuple(map(float, s.grid)), tuple(map(float, s.fgrid)); c.disable(moderngl.DEPTH_TEST | moderngl.BLEND)
        for fb, gr, fine in ((s.cf, g, 0), (s.ff, fg, 1)): fb.use(); s.u("cell", GRID=gr, FINE=fine, **cam); s.v["cell"].render(moderngl.TRIANGLE_STRIP)
        for i, x in enumerate((*s.ct, *s.ft, s.atlas, s.voc)): x.use(i)
        s.sf.use(); s.sf.clear(depth=1.); c.enable(moderngl.DEPTH_TEST); c.depth_func = "<="
        s.u("glyph", A=0, B=1, FA=2, FB=3, ATLAS=4, VOC=5, GRID=g, FGRID=fg, BG=(.016, .016, .034), XT=s.xt, **cam); s.v["glyph"].render(moderngl.TRIANGLE_STRIP)
        for mir in (0, 1):
            (c.enable if mir else c.disable)(moderngl.BLEND); s.u("blade", MIRROR=mir, B=1, FA=2, GRID=g, FGRID=fg, **cam); s.v["blade"].render(moderngl.TRIANGLE_STRIP, instances=s.nb)
        c.disable(moderngl.BLEND); s.u("star", ATLAS=4, XT=s.xt, **cam); s.v["star"].render(moderngl.TRIANGLE_STRIP, instances=s.ns)
        c.disable(moderngl.DEPTH_TEST); c.copy_framebuffer(s.rf, s.sf); s.of.use(); s.st.use(0); s.u("post", S=0, RES=cam["RES"]); s.v["post"].render(moderngl.TRIANGLE_STRIP)
        return np.frombuffer(s.of.read(components=3, alignment=1), np.uint8).reshape(s.size[1], s.size[0], 3)[::-1]


if __name__ == "__main__":
    mode, out = sys.argv[1], sys.argv[2]; L = Look() if mode != "portrait" else Look(fine=(5, 9)); print(L.ctx.info["GL_RENDERER"], "cells", L.grid, "fine", L.fgrid)
    if mode in ("still", "portrait"):
        q = time.perf_counter(); Image.fromarray(L.frame(float(sys.argv[3]) if len(sys.argv) > 3 else 2., mode == "portrait")).save(out); print("%.2f s" % (time.perf_counter() - q))
    else:
        n = int(float(sys.argv[3]) * 30); p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "30", "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "17", "-preset", "veryfast", "-movflags", "+faststart", out], stdin=subprocess.PIPE); q = time.perf_counter()
        for i in range(n): p.stdin.write(np.ascontiguousarray(L.frame(i / 30)).tobytes())
        p.stdin.close(); p.wait(); print("%.2f s/frame" % ((time.perf_counter() - q) / n))
