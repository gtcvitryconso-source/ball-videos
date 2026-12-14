"""Generic voxel 'What will it become?' engine.
A Scene subclass defines: build(), groups(t), and optional emit/night/lights/camera/audio hooks.
"""
import sys, os, math, subprocess, wave
import numpy as np
import moderngl
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 30.0
NFR = int(FPS * DUR)
T_B0, T_B1, FLY = 2.6, 19.0, 1.0

# ------------------------------------------------------------------ colours
WHITE=(0.95,0.95,0.93); RED=(0.90,0.22,0.20); DRED=(0.62,0.14,0.14); DARK=(0.22,0.24,0.29)
GREY=(0.60,0.63,0.68); LGREY=(0.80,0.82,0.85); BLUE=(0.30,0.68,0.98); DBLUE=(0.18,0.35,0.75)
YEL=(0.99,0.80,0.15); GOLD=(0.95,0.66,0.16); GREEN=(0.32,0.70,0.30); DGREEN=(0.13,0.45,0.24)
BROWN=(0.48,0.30,0.17); LBROWN=(0.72,0.52,0.30); ORANGE=(0.98,0.52,0.14); PINK=(0.97,0.55,0.72)
PURPLE=(0.58,0.36,0.88); CYAN=(0.35,0.92,0.95); STONE=(0.68,0.66,0.63); DSTONE=(0.47,0.46,0.45)
BEIGE=(0.93,0.86,0.70); ROCK=(0.52,0.37,0.27); DROCK=(0.27,0.23,0.22); LAVA=(1.0,0.45,0.08)
GLASS=(0.42,0.68,0.90); SNOW=(0.96,0.97,1.0); ASPH=(0.30,0.31,0.34)

# ------------------------------------------------------------------ matrices
def T(v):
    m = np.eye(4); m[:3, 3] = v; return m
def Rx(a):
    c, s = math.cos(a), math.sin(a); m = np.eye(4); m[1,1]=c; m[1,2]=-s; m[2,1]=s; m[2,2]=c; return m
def Ry(a):
    c, s = math.cos(a), math.sin(a); m = np.eye(4); m[0,0]=c; m[0,2]=s; m[2,0]=-s; m[2,2]=c; return m
def Rz(a):
    c, s = math.cos(a), math.sin(a); m = np.eye(4); m[0,0]=c; m[0,1]=-s; m[1,0]=s; m[1,1]=c; return m
def about(p, R): return T(p) @ R @ T(-np.asarray(p, float))
def smooth(a, b, x):
    x = min(max((x - a) / (b - a), 0.0), 1.0); return x * x * (3 - 2 * x)
def ramp(a, b, x): return min(max((x - a) / (b - a), 0.0), 1.0)
def spin_angle(t, t0, t1, wmax):
    """angle of something spinning up linearly from 0 (t0) to wmax rad/s (t1), then constant"""
    if t <= t0: return 0.0
    if t <= t1: return 0.5 * wmax * (t - t0) ** 2 / (t1 - t0)
    return 0.5 * wmax * (t1 - t0) + wmax * (t - t1)

# ------------------------------------------------------------------ particles
class Particles:
    F = ("p", "v", "age", "life", "c0", "c1", "em", "g", "drag", "s0", "s1", "mode", "fy")
    def __init__(s, rng):
        s.rng = rng; s.terrain = None
        s.p = np.zeros((0, 3)); s.v = np.zeros((0, 3)); s.c0 = np.zeros((0, 3)); s.c1 = np.zeros((0, 3))
        for f in ("age", "life", "em", "g", "drag", "s0", "s1", "mode", "fy"): setattr(s, f, np.zeros(0))
    def emit(s, n, pos, vel, life, c0, c1, em=0.0, g=0.0, drag=0.0, s0=1.0, s1=1.0, mode=0, fy=0.0):
        if n <= 0: return
        def b3(x): return np.broadcast_to(np.asarray(x, float), (n, 3)).copy()
        def b1(x): return np.broadcast_to(np.asarray(x, float), (n,)).copy()
        s.p = np.vstack([s.p, b3(pos)]); s.v = np.vstack([s.v, b3(vel)])
        s.c0 = np.vstack([s.c0, b3(c0)]); s.c1 = np.vstack([s.c1, b3(c1)])
        for f, x in (("age", 0), ("life", life), ("em", em), ("g", g), ("drag", drag), ("s0", s0), ("s1", s1), ("mode", mode), ("fy", fy)):
            setattr(s, f, np.r_[getattr(s, f), b1(x)])
    def step(s, dt):
        if len(s.p) == 0: return
        s.age += dt
        s.v[:, 1] -= s.g * dt
        s.v *= np.clip(1 - s.drag * dt, 0, 1)[:, None]
        s.p += s.v * dt
        rng = s.rng
        hit = (s.mode == 1) & (s.p[:, 1] < s.fy)          # flame -> spreading smoke
        if hit.any():
            k = int(hit.sum()); a = rng.uniform(0, 2*math.pi, k); sp = rng.uniform(12, 28, k)
            s.v[hit] = np.c_[sp*np.cos(a), rng.uniform(2, 7, k), sp*np.sin(a)]
            s.p[hit, 1] = s.fy[hit]; s.mode[hit] = 0; s.age[hit] = 0; s.life[hit] = rng.uniform(2.5, 4.5, k)
            s.c0[hit] = (1.0, 0.99, 0.97); s.c1[hit] = (0.92, 0.91, 0.90); s.em[hit] = 0; s.g[hit] = -3.0
            s.drag[hit] = 1.6; s.s0[hit] = rng.uniform(1.4, 2.6, k); s.s1[hit] = s.s0[hit] * 3.0
        kill = np.zeros(len(s.p), bool)
        floor = (s.mode == 2) & (s.p[:, 1] < s.fy)        # dies on floor
        kill |= floor
        if s.terrain is not None:
            m3 = s.mode == 3
            if m3.any():
                ty = s.terrain(s.p[m3, 0], s.p[m3, 2]); idx = np.where(m3)[0]
                below = (s.p[m3, 1] < ty) & (s.v[m3, 1] < 0)
                kill[idx[below]] = True
        keep = (s.age < s.life) & ~kill
        for f in s.F: setattr(s, f, getattr(s, f)[keep])
    def instances(s):
        if len(s.p) == 0: return np.zeros((0, 8), np.float32)
        r = np.clip(s.age / s.life, 0, 1)
        size = (s.s0 + (s.s1 - s.s0) * r) * np.minimum(1, (1 - r) * 5)
        col = s.c0 + (s.c1 - s.c0) * r[:, None]
        return np.c_[s.p, size, col, s.em].astype(np.float32)

# emitter helpers ------------------------------------------------------------
def flame(ps, pos, n, power=1.0, radius=2.0, down=True, speed=(25, 45), fy=0.0, life=(0.35, 0.8), size=(0.9, 1.6)):
    r = ps.rng; a = r.uniform(0, 2*math.pi, n); rr = r.uniform(0, radius, n)
    p = np.asarray(pos) + np.c_[rr*np.cos(a), r.uniform(-0.5, 0.5, n), rr*np.sin(a)]
    sg = -1 if down else 1
    v = np.c_[rr*np.cos(a)*1.5, sg*r.uniform(*speed, n)*(0.4+0.6*power), rr*np.sin(a)*1.5]
    ps.emit(n, p, v, r.uniform(*life, n), (1, 0.92, 0.45), (1, 0.35, 0.05), em=1, s0=r.uniform(*size, n),
            s1=0.4, mode=1 if down else 0, fy=fy)
def smoke(ps, pos, n, spread=1.2, vel=(0, 4, 0), col=(1, 0.99, 0.97), col1=(0.9, 0.9, 0.9), size=(1.0, 2.0), grow=3.0, life=(2.5, 4.0), drag=1.2, g=-2.0):
    r = ps.rng
    s0 = r.uniform(*size, n)
    ps.emit(n, np.asarray(pos) + r.normal(0, spread, (n, 3)), np.asarray(vel) + r.normal(0, 1.5, (n, 3)),
            r.uniform(*life, n), col, col1, em=0, g=g, drag=drag, s0=s0, s1=s0*grow)
def burst(ps, pos, col, n=140, speed=(14, 22)):
    r = ps.rng; d = r.normal(size=(n, 3)); d /= np.linalg.norm(d, axis=1, keepdims=True)
    v = d * r.uniform(*speed, n)[:, None]
    c = np.asarray(col)
    ps.emit(n, pos, v, r.uniform(1.4, 2.3, n), np.minimum(1, c*1.1+0.25), c*0.7, em=1, g=7, drag=1.4,
            s0=r.uniform(0.7, 1.1, n), s1=0.25)
def snow(ps, centre, radius, n, top):
    r = ps.rng; a = r.uniform(0, 2*math.pi, n); rr = radius*np.sqrt(r.uniform(0, 1, n))
    p = np.c_[centre[0]+rr*np.cos(a), np.full(n, top)+r.uniform(0, 8, n), centre[2]+rr*np.sin(a)]
    v = np.c_[r.normal(0, 1, n), -r.uniform(3, 6, n), r.normal(0, 1, n)]
    ps.emit(n, p, v, 14, (1, 1, 1), (1, 1, 1), em=0.35, s0=r.uniform(0.35, 0.6, n), s1=0.35, mode=2, fy=0.2)
def dust(ps, pos, n, speed=(8, 18), col=(0.93, 0.86, 0.76), size=(0.8, 1.6), up=(1, 4)):
    r = ps.rng; a = r.uniform(0, 2*math.pi, n); sp = r.uniform(*speed, n)
    s0 = r.uniform(*size, n)
    ps.emit(n, np.asarray(pos) + np.c_[np.zeros(n), r.uniform(0, 0.5, n), np.zeros(n)],
            np.c_[sp*np.cos(a), r.uniform(*up, n), sp*np.sin(a)], r.uniform(0.8, 1.8, n), col, col, g=-0.5,
            drag=2.0, s0=s0, s1=s0*2.5)

# ------------------------------------------------------------------ scene base
class Scene:
    name = "scene"; word = "THING!"; floorcol = (0.93, 0.84, 0.76)
    az_end = -35; el_end = 12; D_scale = 1.0; ty_scale = 1.0; follow_k = 0.0; T_TEXT = 23.5
    music = (261.6, 329.6, 392.0, 523.3, 392.0, 329.6, 293.7, 349.2, 440.0, 587.3, 440.0, 349.2)
    music_step = 0.25; music_end = 21.0; seed = 1; pile_R = None
    def __init__(s):
        s.cells = {}; s.rng = np.random.default_rng(s.seed)
    def put(s, x, y, z, col, grp=0, em=0, static=False):
        s.cells[(int(x), int(y), int(z))] = (col, grp, em, static)
    def box(s, x0, x1, y0, y1, z0, z1, col, grp=0, em=0):
        for x in range(x0, x1+1):
            for y in range(y0, y1+1):
                for z in range(z0, z1+1): s.put(x, y, z, col, grp, em)
    def build(s): pass
    def groups(s, t): return {}
    def emit(s, ps, t, dt): pass
    def night(s, t): return 0.0
    def emk(s, t): return (0.0, 0.0, 0.0, 0.0)
    emcol = ((0, 0, 0, 0),) * 4
    def gate(s, t): return (0.0, 0.0)        # (threshold y, dir): dir +1 => on below thr, -1 => on above thr
    def light(s, t): return ((0, 0, 0), (1, 0.55, 0.2), 0.0)
    def follow(s, t): return np.zeros(3)
    def cam_extra(s, t): return (0.0, 0.0, 0.0)   # dD, del(deg), daz(deg)
    def sounds(s, A): pass

# ------------------------------------------------------------------ GL shaders
COMMON = """
uniform sampler2D shadow; uniform vec3 ldir; uniform vec3 eye; uniform float night;
uniform vec3 flamepos; uniform float flamek; uniform vec3 flamecol; uniform vec3 floorcol;
vec3 lin(vec3 c){ return pow(max(c,vec3(0.0)), vec3(2.2)); }
float shad(vec4 lp){
  vec3 p = lp.xyz/lp.w*0.5+0.5;
  if (any(lessThan(p.xy, vec2(0.0))) || any(greaterThan(p.xy, vec2(1.0))) || p.z > 1.0) return 1.0;
  vec2 ts = 1.0/vec2(textureSize(shadow,0)); float s = 0.0;
  for(int i=-1;i<=1;i++) for(int j=-1;j<=1;j++)
    s += (p.z - 0.0012 > texture(shadow, p.xy + vec2(i,j)*ts*2.2).r) ? 0.0 : 1.0;
  return s/9.0;
}
vec3 horizonc(){ return mix(vec3(0.99,0.84,0.72), vec3(0.17,0.15,0.32), night); }
float hash(vec3 p){ return fract(sin(dot(p, vec3(12.9898,78.233,37.719)))*43758.5453); }
vec3 skycol(vec3 d){
  float y = clamp(d.y, -0.2, 1.0);
  vec3 top = mix(vec3(0.30,0.52,0.86), vec3(0.02,0.03,0.10), night);
  vec3 mid = mix(vec3(0.62,0.74,0.93), vec3(0.07,0.08,0.22), night);
  vec3 c = mix(horizonc(), mid, smoothstep(0.0, 0.18, y));
  c = mix(c, top, smoothstep(0.18, 0.75, y));
  float st = step(0.9975, hash(floor(d*260.0))) * smoothstep(0.05, 0.3, y) * night;
  return c + vec3(st);
}
vec3 shade(vec3 albedo, vec3 n, vec3 w, vec4 lp, float ao){
  vec3 a = lin(albedo);
  float d = max(dot(n, ldir), 0.0) * shad(lp);
  vec3 sun = vec3(1.0,0.90,0.78) * 1.9 * d * (1.0 - 0.93*night);
  vec3 amb = mix(vec3(0.55,0.45,0.40), vec3(0.45,0.55,0.75), n.y*0.5+0.5) * 0.75 * ao;
  amb *= mix(vec3(1.0), vec3(0.22,0.26,0.45), night);
  vec3 L = flamepos - w;
  vec3 fl = flamecol * flamek * 90.0 / (1.0 + dot(L, L)*0.2) * max(dot(n, normalize(L)), 0.0);
  vec3 c = a * (sun + amb + fl);
  float fog = smoothstep(160.0, 700.0, length(w - eye));
  return mix(c, lin(horizonc()), fog);
}
vec3 tonemap(vec3 c){
  c = c / (1.0 + c*0.35);
  c = pow(c, vec3(1.0/2.2));
  vec2 uv = gl_FragCoord.xy / vec2(1080.0, 1920.0) - 0.5;
  return c * (1.0 - 0.35*dot(uv*vec2(1.0,0.75), uv*vec2(1.0,0.75)));
}
"""
VOX_VS = """
#version 330
in vec3 in_pos;
in vec3 i_start; in vec3 i_tgt; in float i_ts; in vec3 i_col; in float i_grp; in float i_ao; in vec3 i_axis;
in float i_em; in float i_ph;
uniform float t; uniform float fly; uniform mat4 vp; uniform mat4 lvp;
uniform mat4 groups[8]; uniform vec4 emk; uniform vec2 gate;
out vec3 v_col; out vec3 v_loc; out vec4 v_lp; out vec3 v_w; out float v_ao; out float v_e; flat out int v_cls;
flat out vec3 r0; flat out vec3 r1; flat out vec3 r2;
mat3 rot(vec3 a, float ang){ float c=cos(ang), s=sin(ang), C=1.0-c;
  return mat3(c+a.x*a.x*C, a.y*a.x*C+a.z*s, a.z*a.x*C-a.y*s,
              a.x*a.y*C-a.z*s, c+a.y*a.y*C, a.z*a.y*C+a.x*s,
              a.x*a.z*C+a.y*s, a.y*a.z*C-a.x*s, c+a.z*a.z*C); }
void main(){
  float s = clamp((t - i_ts)/fly, 0.0, 1.0);
  float e = s<0.5 ? 4.0*s*s*s : 1.0 - pow(-2.0*s+2.0, 3.0)/2.0;
  float dist = length(i_tgt - i_start);
  vec3 p = mix(i_start, i_tgt, e) + vec3(0.0, (6.0 + 0.35*dist)*sin(3.14159*s), 0.0);
  float dl = t - i_ts - fly;
  if (dl > 0.0 && dl < 0.25) p.y += 0.35*sin(dl/0.25*3.14159);
  mat3 R = rot(i_axis, 3.14159*(1.0 - cos(3.14159*s)));
  mat4 G = groups[int(i_grp+0.5)];
  vec3 w = (G * vec4(R*in_pos + p, 1.0)).xyz;
  mat3 RR = mat3(G) * R;
  r0 = RR[0]; r1 = RR[1]; r2 = RR[2];
  v_loc = in_pos; v_col = i_col; v_w = w; v_lp = lvp*vec4(w,1.0);
  v_ao = mix(1.0, 1.0 - 0.55*smoothstep(0.25, 0.85, i_ao), step(1.0, s));
  int cls = int(i_em+0.5); float em = 0.0;
  if (cls > 0) {
    em = emk[cls-1];
    if (cls == 2) em *= 0.45 + 0.55*(0.5+0.5*sin(t*5.0 + i_ph*6.283));
    if ((cls == 2 || cls == 3) && gate.y != 0.0 && gate.y*(i_tgt.y - gate.x) > 0.0) em = 0.0;
  }
  v_e = em * step(1.0, s); v_cls = cls;
  gl_Position = vp*vec4(w,1.0);
}"""
VOX_FS = "#version 330\n" + COMMON + """
uniform vec4 emcol[4];
in vec3 v_col; in vec3 v_loc; in vec4 v_lp; in vec3 v_w; in float v_ao; in float v_e; flat in int v_cls;
flat in vec3 r0; flat in vec3 r1; flat in vec3 r2;
out vec4 f;
void main(){
  float b = 0.13;
  vec3 q = v_loc; vec3 inner = clamp(q, vec3(-0.5+b), vec3(0.5-b));
  vec3 nl = normalize(q - inner + 1e-5*sign(q));
  vec3 n = normalize(mat3(r0, r1, r2) * nl);
  float edge = smoothstep(0.30, 0.5, length(q - inner)/b*0.5);
  vec3 c = shade(v_col, n, v_w, v_lp, v_ao * (1.0 - 0.10*edge));
  if (v_cls > 0) {
    vec4 ec = emcol[v_cls-1];
    vec3 e = ec.a > 0.5 ? ec.rgb : v_col;
    c = c*(1.0 - 0.7*v_e) + lin(e)*3.6*v_e;
  }
  f = vec4(tonemap(c), 1.0);
}"""
SH_VS = VOX_VS.replace("gl_Position = vp*vec4(w,1.0);", "gl_Position = lvp*vec4(w,1.0); if (int(i_grp+0.5)==7) gl_Position = vec4(0.0,0.0,-5.0,1.0);")
SH_FS = "#version 330\nvoid main(){}"
PART_VS = """
#version 330
in vec3 in_pos; in vec3 in_nrm; in vec3 i_p; in float i_size; in vec3 i_col; in float i_em;
uniform mat4 vp; uniform mat4 lvp;
out vec3 v_col; out vec3 v_n; out vec3 v_w; out vec4 v_lp; out float v_em;
void main(){ vec3 w = in_pos*i_size + i_p; v_w = w; v_n = in_nrm; v_col = i_col; v_em = i_em;
  v_lp = lvp*vec4(w,1.0); gl_Position = vp*vec4(w,1.0); }"""
PART_FS = "#version 330\n" + COMMON + """
in vec3 v_col; in vec3 v_n; in vec3 v_w; in vec4 v_lp; in float v_em; out vec4 f;
void main(){
  vec3 lit = shade(v_col, normalize(v_n), v_w, v_lp, 1.0);
  f = vec4(tonemap(mix(lit, lin(v_col)*3.2, v_em)), 1.0);
}"""
FLOOR_VS = """
#version 330
in vec3 in_pos; uniform mat4 vp; uniform mat4 lvp; out vec3 v_w; out vec4 v_lp;
void main(){ v_w = in_pos; v_lp = lvp*vec4(in_pos,1.0); gl_Position = vp*vec4(in_pos,1.0); }"""
FLOOR_FS = "#version 330\n" + COMMON + """
in vec3 v_w; in vec4 v_lp; out vec4 f;
void main(){
  vec2 g = abs(fract(v_w.xz/4.0) - 0.5);
  float line = 1.0 - smoothstep(0.0, fwidth(v_w.x/4.0)*1.5 + 0.004, 0.5 - max(g.x, g.y));
  vec3 alb = mix(floorcol, floorcol*0.92, line*0.6);
  f = vec4(tonemap(shade(alb, vec3(0,1,0), v_w, v_lp, 1.0)), 1.0);
}"""
SKY_VS = """
#version 330
in vec2 in_xy; out vec2 v_xy; void main(){ v_xy = in_xy; gl_Position = vec4(in_xy, 0.9999, 1.0); }"""
SKY_FS = "#version 330\n" + COMMON + """
in vec2 v_xy; uniform mat4 ivp; out vec4 f;
void main(){
  vec4 a = ivp*vec4(v_xy, -1.0, 1.0); vec4 b = ivp*vec4(v_xy, 1.0, 1.0);
  vec3 d = normalize(b.xyz/b.w - a.xyz/a.w);
  f = vec4(tonemap(lin(skycol(d))), 1.0);
}"""

def look_at(eye, tgt):
    f = tgt - eye; f = f / np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r); u = np.cross(r, f)
    m = np.eye(4); m[0, :3] = r; m[1, :3] = u; m[2, :3] = -f; m[:3, 3] = -m[:3, :3] @ eye
    return m
def persp(fovy, asp, n, f):
    t = 1 / math.tan(fovy / 2)
    return np.array([[t/asp,0,0,0],[0,t,0,0],[0,0,(f+n)/(n-f),2*f*n/(n-f)],[0,0,-1,0]])
def ortho(l, r, b, t, n, f):
    return np.array([[2/(r-l),0,0,-(r+l)/(r-l)],[0,2/(t-b),0,-(t+b)/(t-b)],[0,0,-2/(f-n),-(f+n)/(f-n)],[0,0,0,1]])
def m32(m): return np.ascontiguousarray(np.asarray(m).T, dtype=np.float32).tobytes()

FONT = next((f for f in ("/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf", __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "fonts", "Inter-Bold.otf")) if __import__("os").path.exists(f)))
def text_img(txt, size, maxw=980):
    while True:
        f = ImageFont.truetype(FONT, size); sw = max(4, size // 9)
        bb = f.getbbox(txt, stroke_width=sw)
        if bb[2] - bb[0] <= maxw or size < 40: break
        size = int(size * 0.92)
    im = Image.new("RGBA", (bb[2]-bb[0]+60, bb[3]-bb[1]+60), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((30-bb[0], 38-bb[1]), txt, font=f, fill=(0, 0, 0, 90), stroke_width=sw, stroke_fill=(0, 0, 0, 90))
    ImageDraw.Draw(im).text((30-bb[0], 30-bb[1]), txt, font=f, fill=(255, 255, 255, 255), stroke_width=sw, stroke_fill=(28, 30, 40, 255))
    return Image.alpha_composite(sh, im)
def paste(frame, img, cx, cy, sc, a):
    if a <= 0 or sc <= 0: return
    w2, h2 = max(1, int(img.width*sc)), max(1, int(img.height*sc))
    arr = np.asarray(img.resize((w2, h2), Image.LANCZOS), np.float32) / 255
    x0, y0 = cx - w2//2, cy - h2//2
    xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0+w2, W), min(y0+h2, H)
    sub = arr[ya-y0:yb-y0, xa-x0:xb-x0]; al = sub[..., 3:4] * a
    reg = frame[ya:yb, xa:xb].astype(np.float32) / 255
    frame[ya:yb, xa:xb] = ((reg*(1-al) + sub[..., :3]*al) * 255).astype(np.uint8)
def pop(u):
    if u <= 0: return 0
    return 1 + 0.25*math.exp(-7*u)*math.sin(16*u + 0.6) if u > 0.1 else u/0.1 * 1.15

# ------------------------------------------------------------------ renderer
class Renderer:
    def __init__(s, sc):
        s.sc = sc; rng = sc.rng
        sc.build()
        keys = np.array(list(sc.cells.keys()), np.int32)
        vals = [sc.cells[tuple(k)] for k in keys.tolist()]
        cols = np.array([v[0] for v in vals], np.float32); grp = np.array([v[1] for v in vals], np.float32)
        em = np.array([v[2] for v in vals], np.float32); static = np.array([v[3] for v in vals], bool)
        kset = set(map(tuple, keys.tolist()))
        # hide voxels fully enclosed by voxels of the same group
        gmap = {tuple(k): g for k, g in zip(keys.tolist(), grp.tolist())}
        nb6 = [(1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)]
        vis = np.array([not all(gmap.get((k[0]+a, k[1]+b, k[2]+c)) == g for a, b, c in nb6)
                        for k, g in zip(keys.tolist(), grp.tolist())])
        keys, cols, grp, em, static = keys[vis], cols[vis], grp[vis], em[vis], static[vis]
        nb26 = [(a,b,c) for a in (-1,0,1) for b in (-1,0,1) for c in (-1,0,1) if (a,b,c) != (0,0,0)]
        ao = np.array([sum((k[0]+a, k[1]+b, k[2]+c) in kset for a, b, c in nb26) for k in keys.tolist()], np.float32) / 26
        tgt = keys.astype(np.float32) + np.array([0, 0.5, 0], np.float32)
        N = len(tgt); s.N = N
        dyn = ~static
        # build order: bottom-up with noise
        score = tgt[:, 1] + rng.uniform(0, 2.5, N)
        order = np.argsort(np.argsort(score[dyn]))
        u = order / max(1, dyn.sum() - 1)
        ts = np.full(N, -100.0, np.float32); ts[dyn] = T_B0 + (T_B1 - T_B0) * (u ** 0.9)
        # piles per colour
        start = tgt.copy()
        foot = float(np.max(np.hypot(tgt[dyn, 0], tgt[dyn, 2])))
        ucols = sorted({tuple(c) for c in cols[dyn].tolist()})
        piles = []
        for c in ucols:
            idx = np.where(dyn & np.all(np.isclose(cols, c), axis=1))[0]; n = len(idx)
            side = int(math.ceil(math.sqrt(n / 7.0))) + 2
            pile = []; h = 0
            while len(pile) < n:
                sd = max(2, side - h)
                pile += [(x - sd/2 + 0.5, h + 0.5, z - sd/2 + 0.5) for x in range(sd) for z in range(sd)]
                h += 1
            pile = np.array(pile[:n], np.float32)
            piles.append((c, idx, pile, side))
        maxside = max(p[3] for p in piles)
        R = sc.pile_R if sc.pile_R else foot + 8 + maxside * 0.8
        for i, (c, idx, pile, side) in enumerate(piles):
            a = 0.3 + 2*math.pi*i/len(piles)
            centre = np.array([R*math.cos(a), 0, R*math.sin(a)], np.float32)
            ov = idx[np.argsort(ts[idx])]; op = np.argsort(-pile[:, 1] + rng.uniform(0, 0.3, len(idx)))
            start[ov] = pile[op] + centre
        axis = rng.normal(size=(N, 3)).astype(np.float32); axis /= np.linalg.norm(axis, axis=1, keepdims=True)
        ph = rng.uniform(0, 1, N).astype(np.float32)
        s.ts = ts; s.dyn = dyn
        # framing
        lo, hi = tgt[dyn].min(0), tgt[dyn].max(0)
        s.height = float(hi[1]); s.width = float(2*foot)
        s.ty_end = (0.42 * s.height + 2) * sc.ty_scale
        s.D_end = max(s.height * 1.55, foot * 3.4) * sc.D_scale
        s.foot = foot
        print(f"{sc.name}: voxels {N} height {s.height:.0f} foot {foot:.0f} piles {len(piles)}", file=sys.stderr)

        ctx = s.ctx = moderngl.create_standalone_context(backend="egl")
        faces = []
        for ax in range(3):
            for sg in (-1, 1):
                n = np.zeros(3); n[ax] = sg; a, b = [i for i in range(3) if i != ax]; q = []
                for (ua, ub) in ((-1,-1),(1,-1),(1,1),(-1,-1),(1,1),(-1,1)):
                    p = np.zeros(3); p[ax] = sg*0.5; p[a] = ua*0.5; p[b] = ub*0.5; q.append(p)
                if np.dot(np.cross(q[1]-q[0], q[2]-q[0]), n) < 0: q = [q[0], q[2], q[1], q[3], q[5], q[4]]
                faces += [np.r_[p, n] for p in q]
        cube = ctx.buffer(np.array(faces, np.float32).tobytes())
        s.vprog = ctx.program(vertex_shader=VOX_VS, fragment_shader=VOX_FS)
        s.sprog = ctx.program(vertex_shader=SH_VS, fragment_shader=SH_FS)
        s.pprog = ctx.program(vertex_shader=PART_VS, fragment_shader=PART_FS)
        s.fprog = ctx.program(vertex_shader=FLOOR_VS, fragment_shader=FLOOR_FS)
        s.kprog = ctx.program(vertex_shader=SKY_VS, fragment_shader=SKY_FS)
        inst = np.c_[start, tgt, ts, cols, grp, ao, axis, em, ph].astype(np.float32)
        ib = ctx.buffer(inst.tobytes())
        ifmt = (ib, "3f 3f 1f 3f 1f 1f 3f 1f 1f/i", "i_start", "i_tgt", "i_ts", "i_col", "i_grp", "i_ao", "i_axis", "i_em", "i_ph")
        s.vvao = ctx.vertex_array(s.vprog, [(cube, "3f 3x4", "in_pos"), ifmt], skip_errors=True)
        s.svao = ctx.vertex_array(s.sprog, [(cube, "3f 3x4", "in_pos"), ifmt], skip_errors=True)
        s.PMAX = 30000
        s.pbuf = ctx.buffer(reserve=s.PMAX * 32)
        s.pvao = ctx.vertex_array(s.pprog, [(cube, "3f 3f", "in_pos", "in_nrm"), (s.pbuf, "3f 1f 3f 1f/i", "i_p", "i_size", "i_col", "i_em")])
        G = 5000.0
        s.fvao = ctx.vertex_array(s.fprog, [(ctx.buffer(np.array([[-G,0,-G],[G,0,G],[G,0,-G],[-G,0,-G],[-G,0,G],[G,0,G]], np.float32).tobytes()), "3f", "in_pos")])
        s.kvao = ctx.vertex_array(s.kprog, [(ctx.buffer(np.array([[-1,-1],[1,-1],[1,1],[-1,-1],[1,1],[-1,1]], np.float32).tobytes()), "2f", "in_xy")])
        SM = 4096
        s.stex = ctx.depth_texture((SM, SM)); s.stex.filter = (moderngl.LINEAR, moderngl.LINEAR); s.stex.compare_func = ""
        s.sfbo = ctx.framebuffer(depth_attachment=s.stex)
        s.mfbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((W, H), 4, samples=4)],
                                 depth_attachment=ctx.depth_renderbuffer((W, H), samples=4))
        s.rfbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((W, H), 4)])
        s.LDIR = np.array([-0.62, 0.62, 0.48]); s.LDIR /= np.linalg.norm(s.LDIR)
        ext = max(75, foot + 30)
        s.light_vp = ortho(-ext, ext, -ext, ext, 1, 900) @ look_at(s.LDIR * 400, np.array([0, 10, 0]))
        s.proj = persp(math.radians(44), W / H, 1.0, 40000.0)
        for p in s.progs():
            s.setu(p, "lvp", m32(s.light_vp)); s.setu(p, "ldir", tuple(s.LDIR)); s.setu(p, "shadow", 0)
            s.setu(p, "fly", FLY); s.setu(p, "floorcol", tuple(sc.floorcol))
        s.setu(s.vprog, "emcol", np.array(sc.emcol, np.float32).tobytes())
        s.parts = Particles(rng)
        s.TITLE = [text_img("WHAT WILL IT", 96), text_img("BECOME?", 132)]
        s.REVEAL = text_img(sc.word, 200)

    def progs(s): return (s.vprog, s.sprog, s.pprog, s.fprog, s.kprog)
    @staticmethod
    def setu(p, name, val):
        if name in p:
            if isinstance(val, bytes): p[name].write(val)
            else: p[name].value = val

    def camera(s, t):
        sc = s.sc
        k = smooth(0, 20.5, t)
        dD, dEl, dAz = sc.cam_extra(t)
        az = math.radians(sc.az_end) - math.radians(250) * (1 - k) ** 1.4 + math.radians(4) * t / 30 + math.radians(dAz)
        el = math.radians(36 - (36 - sc.el_end) * k + dEl)
        D = s.D_end * (1.55 - 0.55 * k) + dD
        tgt = np.array([0, s.ty_end * (0.75 + 0.25 * k), 0]) + sc.follow_k * sc.follow(t)
        eye = tgt + D * np.array([math.sin(az)*math.cos(el), math.sin(el), math.cos(az)*math.cos(el)])
        eye[1] = max(eye[1], 2.5)
        return eye, tgt

    def overlay(s, fr, t):
        if t < 3.6:
            out = 1 - smooth(3.0, 3.6, t)
            paste(fr, s.TITLE[0], W//2, 250, pop(t - 0.15), out * min(1, max(0, (t-0.15)*8)))
            paste(fr, s.TITLE[1], W//2, 380, pop(t - 0.45), out * min(1, max(0, (t-0.45)*8)))
        if t >= s.sc.T_TEXT:
            u = t - s.sc.T_TEXT
            paste(fr, s.REVEAL, W//2, 330, pop(u), min(1, u*8))
        return fr

    def render(s, t):
        sc = s.sc; ctx = s.ctx
        eye, tgt = s.camera(t)
        vp = s.proj @ look_at(eye, tgt)
        gm = np.tile(np.eye(4), (8, 1, 1))
        for g, m in sc.groups(t).items(): gm[g] = m
        gbytes = np.ascontiguousarray(gm.transpose(0, 2, 1), np.float32).tobytes()
        lp, lc, lk = sc.light(t)
        for p in s.progs():
            s.setu(p, "t", t); s.setu(p, "vp", m32(vp)); s.setu(p, "eye", tuple(eye))
            s.setu(p, "night", float(sc.night(t))); s.setu(p, "flamepos", tuple(map(float, lp)))
            s.setu(p, "flamecol", tuple(map(float, lc))); s.setu(p, "flamek", float(lk))
            s.setu(p, "groups", gbytes); s.setu(p, "emk", tuple(map(float, sc.emk(t))))
            s.setu(p, "gate", tuple(map(float, sc.gate(t))))
        s.setu(s.kprog, "ivp", m32(np.linalg.inv(vp)))
        pi = s.parts.instances()[:s.PMAX]
        if len(pi): s.pbuf.write(pi.tobytes())
        ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
        s.sfbo.use(); s.sfbo.clear(depth=1.0); s.svao.render(instances=s.N)
        s.mfbo.use(); s.mfbo.clear(0, 0, 0, 1); s.stex.use(0)
        ctx.disable(moderngl.CULL_FACE); ctx.depth_func = "<="
        s.kvao.render(); s.fvao.render()
        ctx.enable(moderngl.CULL_FACE)
        s.vvao.render(instances=s.N)
        if len(pi): s.pvao.render(instances=len(pi))
        ctx.copy_framebuffer(s.rfbo, s.mfbo)
        fr = np.frombuffer(s.rfbo.read(components=3), np.uint8).reshape(H, W, 3)[::-1].copy()
        return s.overlay(fr, t)

    def step(s, t):
        dt = 1 / FPS
        s.sc.emit(s.parts, t, dt)
        s.parts.step(dt)

# ------------------------------------------------------------------ audio
class Audio:
    sr = 44100
    def __init__(s, rng):
        s.n = int(s.sr * DUR); s.out = np.zeros(s.n); s.tt = np.arange(s.n) / s.sr; s.rng = rng
        s.noise = rng.standard_normal(s.n)
    def seg(s, t0, t1):
        a, b = int(max(0, t0) * s.sr), int(min(DUR, t1) * s.sr); return a, b
    @staticmethod
    def lp(x, k): return np.convolve(x, np.ones(k) / k, "same")
    def tone(s, t0, f, dur, amp, decay=6.0, harm=0.3):
        a, b = s.seg(t0, t0 + dur); x = s.tt[a:b] - t0
        s.out[a:b] += amp * np.exp(-x * decay) * (np.sin(2*np.pi*f*x) + harm*np.sin(4*np.pi*f*x)) * np.minimum(1, x*400)
    def music(s, notes, step, t_end, t0=0.1):
        for i in range(int((t_end - t0) / step)):
            f = notes[i % len(notes)] * (1 if (i // 24) % 2 == 0 else 1.122)
            s.tone(t0 + i*step, f, 0.6, 0.05 + 0.05*min(1, i*step/18), decay=6)
    def ticks(s, times):
        for k, tl in enumerate(np.sort(times)):
            a, b = s.seg(tl, tl + 0.04)
            if b <= a: continue
            x = s.tt[a:b] - tl; f = s.rng.uniform(1800, 2600) * (1 + 0.4*k/len(times))
            s.out[a:b] += 0.05*np.exp(-x*160)*np.sin(2*np.pi*f*x)
    def rumble(s, t0, t1, amp=0.9, attack=2.0, release=2.0, k=60):
        a, b = s.seg(t0, t1); x = s.tt[a:b] - t0
        env = np.minimum(1, x/attack)**1.5 * np.minimum(1, (t1 - s.tt[a:b])/release)
        r = s.lp(s.lp(s.noise[a:b], k), k // 2); r /= np.abs(r).max() + 1e-9
        s.out[a:b] += amp * env * r
    def hiss(s, t0, t1, amp=0.2, k=4, attack=0.3, release=0.4):
        a, b = s.seg(t0, t1); x = s.tt[a:b] - t0
        env = np.minimum(1, x/attack) * np.minimum(1, (t1 - s.tt[a:b])/release)
        r = s.noise[a:b] - s.lp(s.noise[a:b], k * 6) ; r = s.lp(r, k); r /= np.abs(r).max() + 1e-9
        s.out[a:b] += amp * env * r
    def engine(s, t0, t1, f0, f1, amp=0.15, attack=0.5, release=0.6, wobble=0.0):
        a, b = s.seg(t0, t1); x = s.tt[a:b] - t0; L = max(1e-6, t1 - t0)
        f = f0 + (f1 - f0) * np.clip(x / L, 0, 1) ** 0.7
        f = f * (1 + wobble * np.sin(2*np.pi*3*x))
        ph = 2*np.pi*np.cumsum(f) / s.sr
        saw = 2*((ph/(2*np.pi)) % 1) - 1
        sig = s.lp(saw, 6) + 0.5*np.sin(ph*0.5)
        env = np.minimum(1, x/attack) * np.minimum(1, (t1 - s.tt[a:b])/release)
        s.out[a:b] += amp * env * sig
    def chop(s, t0, t1, r0, r1, amp=0.5):
        tcur = t0
        while tcur < t1:
            u = (tcur - t0) / (t1 - t0); rate = r0 + (r1 - r0) * min(1, u * 1.6)
            a, b = s.seg(tcur, tcur + 0.09)
            if b > a:
                x = s.tt[a:b] - tcur
                s.out[a:b] += amp * min(1, u*3+0.2) * np.exp(-x*45) * s.lp(s.noise[a:b], 40) * 6
            tcur += 1.0 / rate
    def boom(s, t, amp=0.8):
        a, b = s.seg(t, t + 1.5); x = s.tt[a:b] - t
        r = s.lp(s.noise[a:b], 50) * 5
        s.out[a:b] += amp * np.exp(-x*4.5) * (r + 0.8*np.sin(2*np.pi*(55 - 20*x)*x))
    def crackle(s, t0, t1, amp=0.25, density=0.004):
        a, b = s.seg(t0, t1); m = s.rng.random(b - a) < density
        x = s.tt[a:b] - t0; env = np.exp(-x * 1.5)
        s.out[a:b] += amp * env * s.lp(m * s.noise[a:b] * 3, 3)
    def chime(s, t, amp=0.18, notes=(523.3, 659.3, 784.0, 1046.5), gap=0.08):
        for j, f in enumerate(notes): s.tone(t + j*gap, f, 2.5, amp, decay=2.0, harm=0.2)
    def bells(s, t0, t1, amp=0.06):
        tcur = t0
        while tcur < t1:
            for f in (2093, 2637, 3136): s.tone(tcur + s.rng.uniform(0, 0.03), f * s.rng.uniform(0.98, 1.02), 0.25, amp, decay=14, harm=0.5)
            tcur += s.rng.uniform(0.12, 0.55) + (s.rng.uniform(0.4, 1.2) if s.rng.random() < 0.2 else 0)
    def beep(s, t, f, dur=0.12, amp=0.12):
        a, b = s.seg(t, t + dur); x = s.tt[a:b] - t
        s.out[a:b] += amp * np.sign(np.sin(2*np.pi*f*x)) * 0.5 * np.minimum(1, (dur - x)*60) * np.minimum(1, x*300)
    def sweep(s, t0, t1, f0, f1, amp=0.1):
        a, b = s.seg(t0, t1); x = s.tt[a:b] - t0
        f = f0 * (f1/f0) ** (x / (t1 - t0)); ph = 2*np.pi*np.cumsum(f)/s.sr
        s.out[a:b] += amp * np.sin(ph) * (0.7 + 0.3*np.sin(2*np.pi*14*x)) * np.minimum(1, (t1 - s.tt[a:b])*20)
    def thud(s, t, amp=0.8):
        a, b = s.seg(t, t + 0.5); x = s.tt[a:b] - t
        s.out[a:b] += amp * np.exp(-x*12) * np.sin(2*np.pi*(70 - 40*x)*x) + 0.3*amp*np.exp(-x*30)*s.lp(s.noise[a:b], 20)*4
    def write(s, path):
        o = s.out * np.minimum(1, (DUR - s.tt) / 1.0)
        o = np.tanh(o / (np.abs(o).max() + 1e-9) * 1.4) * 0.9
        st = np.repeat((o * 32767).astype(np.int16)[:, None], 2, 1)
        with wave.open(path, "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(s.sr); w.writeframes(st.tobytes())

# ------------------------------------------------------------------ main
def run(sc, out=None, frames=None, stills=None):
    R = Renderer(sc)
    want = set(frames) if frames else None
    if want is None:
        A = Audio(np.random.default_rng(sc.seed + 100))
        A.music(sc.music, sc.music_step, sc.music_end)
        A.ticks(R.ts[R.dyn] + FLY)
        sc.sounds(A)
        wav = out.replace(".mp4", ".wav"); tmp = out.replace(".mp4", ".tmp.mp4"); A.write(wav)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
            "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp],
            stdin=subprocess.PIPE)
    for fi in range(NFR):
        t = fi / FPS
        if want is None:
            ff.stdin.write(R.render(t).tobytes())
            if fi % 150 == 0: print(sc.name, "frame", fi, file=sys.stderr, flush=True)
        elif fi in want:
            Image.fromarray(R.render(t)).save(f"{stills}/{sc.name}_{fi:04d}.jpg", quality=88)
            if fi == max(want): break
        R.step(t)
    if want is None:
        ff.stdin.close()
        if ff.wait() == 0:
            os.replace(tmp, out); os.remove(wav); print("done", out, file=sys.stderr)
