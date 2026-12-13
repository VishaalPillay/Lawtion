/**
 * The LAWTION glass mic: a ray-marched glass studio microphone (grille head, yoke, stem,
 * base) that refracts a 2D scene texture, with Style 2's three-sample colour split,
 * fresnel rim and two speculars. Ported from the GlassHero in Nikhil's Style 2.
 *
 * Uniforms
 *   T  scene texture        S  canvas size (px)       P  glass position (world units)
 *   A  yaw, tilt (radians)  Rr head corner radius     G  rim glow (voice level adds to it)
 *   B  backdrop (1 = the scene fills the canvas, 0 = only the mic is drawn, see-through)
 *   Z  camera distance (smaller = closer; the welcome flies it right through the mic)
 */
export const VERTEX_SHADER = "attribute vec2 p;void main(){gl_Position=vec4(p,0.,1.);}";

export const FRAGMENT_SHADER = `
precision highp float;
uniform sampler2D T;
uniform vec2 S;
uniform vec2 P;
uniform vec2 A;
uniform float Rr;
uniform float G;
uniform float Z;
uniform float B;
mat3 M;

mat3 rx(float a){float c=cos(a),s=sin(a);return mat3(1.,0.,0.,0.,c,-s,0.,s,c);}
mat3 ry(float a){float c=cos(a),s=sin(a);return mat3(c,0.,s,0.,1.,0.,-s,0.,c);}
float bx(vec3 p,vec3 b,float r){vec3 q=abs(p)-b+r;return length(max(q,0.))+min(max(q.x,max(q.y,q.z)),0.)-r;}
float cap(vec3 p,vec3 a,vec3 b,float r){vec3 pa=p-a,ba=b-a;float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.);return length(pa-ba*h)-r;}
float sm(float a,float b,float k){float h=clamp(.5+.5*(b-a)/k,0.,1.);return mix(b,a,h)-k*h*(1.-h);}

float mp(vec3 p){
  p-=vec3(P,0.);
  p=M*p;
  vec3 hp=p-vec3(0.,.2,0.);
  float hd=bx(hp,vec3(.19,.24,.19),Rr);
  hd+=.0035*sin(hp.y*120.)*smoothstep(.22,.08,abs(hp.y));
  vec3 yp=p-vec3(0.,.06,0.);
  vec2 q=vec2(length(yp.xy)-.27,yp.z);
  float yk=max(length(q)-.022,yp.y);
  float st=cap(p,vec3(0.,-.21,0.),vec3(0.,-.42,0.),.024);
  vec3 bp=p-vec3(0.,-.45,0.);
  vec2 dd=vec2(length(bp.xz)-.15,abs(bp.y)-.018);
  float bs=min(max(dd.x,dd.y),0.)+length(max(dd,0.))-.012;
  float d=sm(hd,yk,.02);
  d=sm(d,st,.03);
  return sm(d,bs,.03);
}

vec3 nr(vec3 p){
  vec2 e=vec2(.0015,0.);
  return normalize(vec3(mp(p+e.xyy)-mp(p-e.xyy),mp(p+e.yxy)-mp(p-e.yxy),mp(p+e.yyx)-mp(p-e.yyx)));
}

void main(){
  vec2 uv=gl_FragCoord.xy/S;
  vec2 sp=(gl_FragCoord.xy-.5*S)/S.y;
  M=rx(A.y)*ry(A.x);
  vec3 ro=vec3(0.,0.,Z);
  vec3 rd=normalize(vec3(sp,-1.9));
  vec3 col=texture2D(T,uv).rgb;
  vec3 oc=ro-vec3(P,0.);
  float b=dot(oc,rd);
  float cc=dot(oc,oc)-.6;
  if(b*b-cc<0.){gl_FragColor=vec4(col*B,B);return;}
  float t=max(0.,-b-sqrt(b*b-cc));
  float o=B;
  bool h=false;
  for(int i=0;i<110;i++){
    float d=mp(ro+rd*t);
    if(d<.0008){h=true;break;}
    t+=d*.9;
    if(t>12.)break;
  }
  if(h){
    vec3 q=ro+rd*t;
    vec3 n=nr(q);
    float f=pow(1.-max(dot(-rd,n),0.),2.6);
    vec2 a=vec2(S.y/S.x,1.);
    // Up against the glass it clears, so the camera can go in through it and see the scene.
    float k=smoothstep(0.,.18,t);
    // With no backdrop the glass itself clears too as it goes by, onto whatever is behind.
    o=mix(smoothstep(.02,.4,t),1.,B);
    vec2 l=-(q.xy-P)*.1;
    float r=texture2D(T,uv+((refract(rd,n,.704).xy-rd.xy)*.55+l)*a*k).r;
    float g=texture2D(T,uv+((refract(rd,n,.685).xy-rd.xy)*.55+l)*a*k).g;
    float bl=texture2D(T,uv+((refract(rd,n,.662).xy-rd.xy)*.55+l)*a*k).b;
    vec3 L=normalize(vec3(-.5,.8,.7));
    float s1=pow(max(dot(n,normalize(L-rd)),0.),90.);
    float s2=pow(max(dot(n,normalize(normalize(vec3(.7,-.3,.6))-rd)),0.),40.)*.35;
    col=vec3(r,g,bl)*mix(1.,mix(1.04,.78,smoothstep(0.,.9,f)),k)+vec3(k)*(s1*1.4+s2+f*G);
  }
  gl_FragColor=vec4(col*o,o);
}
`;
