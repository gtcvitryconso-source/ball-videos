"""Voxel 'What will it become?' v2: colour piles -> voxels fly one by one -> rocket -> ignition + liftoff.
Usage: python3 rocket_build.py out.mp4 [--frames 30,300 --stills dir]
"""
import sys, os, math, subprocess, wave, argparse
import numpy as np
import moderngl
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DUR = 1080, 1920, 30, 30.0
NFR = int(FPS * DUR)
rng = np.random.default_rng(11)

WHITE = (0.95, 0.95, 0.93); RED = (0.90, 0.22, 0.20); DARK = (0.22, 0.24, 0.29)
GREY = (0.60, 0.63, 0.68); BLUE = (0.30, 0.68, 0.98); YEL = (0.99, 0.78, 0.15)
PALETTE = {WHITE: "white", RED: "red", DARK: "dark", GREY: "grey", BLUE: "blue", YEL: "yellow"}

# ------------------------------------------------------------------ model (grp 0 = pad, 1 = rocket)
cells = {}
def put(x, y, z, col, grp): cells[(x, y, z)] = (col, grp)

BASE = 3  # rocket bottom y
# pad: 25x25 slab, 2 thick, hazard stripes on rim
for x in range(-12, 13):
    for z in range(-12, 13):
        for y in (0, 1):
            rim = max(abs(x), abs(z)) == 12
            col = (YEL if ((x + z) // 2) % 2 == 0 else DARK) if rim and y == 1 else GREY
            put(x, y, z, col, 0)
# flame trench ring (dark) under rocket
for x in range(-4, 5):
    for z in range(-4, 5):
        if x*x + z*z <= 16:
            put(x, 2, z, DARK, 0)
# tower (lattice) at x 14..16, z -2..0
for y in range(0, 44):
    for x in (14, 16):
        for z in (-2, 0):
            put(x, y, z, RED if y % 8 < 4 else WHITE, 0)
    if y % 4 == 0:
        for x in range(14, 17):
            for z in range(-2, 1):
                put(x, y, z, GREY, 0)
for x in range(7, 14):  # access arm
    put(x, 30, -1, GREY, 0)
put(15, 44, -1, RED, 0); put(15, 45, -1, YEL, 0)
# rocket
def rocket_r(y):
    if y < 6: return 3.0 + 0.5 * y / 6            # nozzle
    if y < 34: return 5.3                          # body
    u = (y - 34) / 12.0
    return max(0.0, 5.3 * (1 - u ** 1.35))         # nose
for y in range(0, 47):
    r = rocket_r(y)
    if r <= 0.4: continue
    for x in range(-7, 8):
        for z in range(-7, 8):
            d = math.hypot(x, z)
            if d > r: continue
            if y < 6: col = DARK
            elif y >= 38: col = RED
            elif y in (10, 11, 31, 32): col = RED
            else: col = WHITE
            # porthole facing +z and -x
            for (wx, wz) in ((0, 1), (-1, 0)):
                if (x*wx + z*wz) > r - 1.6 and abs(y - 24.5) ** 2 + (x*wz - z*wx) ** 2 <= 6.5:
                    col = BLUE if abs(y - 24.5) ** 2 + (x*wz - z*wx) ** 2 <= 3.5 else GREY
            put(x, y + BASE, z, col, 1)
# fins (4)
for (ax, az) in ((1, 0), (-1, 0), (0, 1), (0, -1)):
    for k in range(5, 10):         # radial extent
        top = 18 - (k - 5) * 1.6
        for y in range(6, int(top)):
            put(ax * k, y + BASE - 2, az * k, RED, 1)
            if k < 9:
                put(ax * k + (az != 0), y + BASE - 2, az * k + (ax != 0), RED, 1) if False else None

keys = np.array(list(cells.keys()), np.int32)
cols = np.array([cells[tuple(k)][0] for k in keys.tolist()], np.float32)
grp = np.array([cells[tuple(k)][1] for k in keys.tolist()], np.float32)
kset = set(map(tuple, keys.tolist()))
# drop hidden voxels
nb6 = np.array([(1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1)])
vis = np.array([not all(tuple(k + d) in kset for d in nb6) for k in keys])
keys, cols, grp = keys[vis], cols[vis], grp[vis]
# AO: fraction of filled 26-neighbours
nb26 = np.array([(a,b,c) for a in (-1,0,1) for b in (-1,0,1) for c in (-1,0,1) if (a,b,c) != (0,0,0)])
ao = np.array([sum(tuple(k + d) in kset for d in nb26) for k in keys], np.float32) / 26.0
target = keys.astype(np.float32) + np.array([0, 0.5, 0], np.float32)
N = len(target)
print("voxels", N, file=sys.stderr)

# ------------------------------------------------------------------ build order + piles
# order: pad first (by y), then rocket bottom-up, tower interleaved; noise for organic feel
score = target[:, 1] + grp * 3 + rng.uniform(0, 2.5, N)
score[grp == 0] = target[grp == 0, 1] * 0.5 + rng.uniform(0, 2, (grp == 0).sum())
score[(grp == 0) & (target[:, 1] > 2.5)] += 12   # tower builds alongside rocket
rank = np.argsort(np.argsort(score))
u = rank / (N - 1)
T_BUILD0, T_BUILD1, FLY = 2.6, 18.6, 1.0
ts = T_BUILD0 + (T_BUILD1 - T_BUILD0) * (u ** 0.9)

# one heap per colour, on a ring around the pad
start = np.zeros_like(target)
names = list(PALETTE)
ring_ang = {c: a for c, a in zip(names, np.linspace(0.3, 0.3 + 2*math.pi, len(names), endpoint=False))}
for c in names:
    idx = np.where(np.all(np.isclose(cols, c), axis=1))[0]
    if len(idx) == 0: continue
    n = len(idx)
    # heap cells: square layers shrinking upward (stepped pyramid)
    side = int(math.ceil(math.sqrt(n / 7.0))) + 2
    pile = []
    h = 0
    while len(pile) < n:
        s = max(2, side - h)
        for x in range(s):
            for z in range(s):
                pile.append((x - s/2 + 0.5, h + 0.5, z - s/2 + 0.5))
        h += 1
    

    pile = np.array(pile[:n], np.float32)
    # voxels built first take from the top of the heap
    order_v = idx[np.argsort(ts[idx])]
    order_p = np.argsort(-pile[:, 1] + rng.uniform(0, 0.3, n))
    a = ring_ang[c]; R = 30 + side * 0.6
    centre = np.array([R * math.cos(a), 0, R * math.sin(a)], np.float32)
    start[order_v] = pile[order_p] + centre
spin_axis = rng.normal(size=(N, 3)).astype(np.float32)
spin_axis /= np.linalg.norm(spin_axis, axis=1, keepdims=True)

# ------------------------------------------------------------------ timeline
T_IGN, T_LIFT, T_TEXT = 20.8, 23.2, 24.6
def lift(t):
    if t < T_LIFT: return 0.0
    d = t - T_LIFT
    return 1.5 * d * d + 0.32 * d ** 3
def shake(t):
    if t < T_IGN: return np.zeros(3)
    a = min(1, (t - T_IGN) / 2) * (0.12 if t < T_LIFT + 1.5 else 0.05)
    return a * np.array([math.sin(t*71), 0, math.cos(t*63)])

# ------------------------------------------------------------------ particles (flame / smoke), stepped per frame
class Particles:
    def __init__(s):
        s.p = np.zeros((0, 3)); s.v = np.zeros((0, 3)); s.age = np.zeros(0); s.life = np.zeros(0)
        s.kind = np.zeros(0); s.size0 = np.zeros(0)
    def emit(s, n, pos, vel, life, kind, size):
        s.p = np.vstack([s.p, pos]); s.v = np.vstack([s.v, vel]); s.age = np.r_[s.age, np.zeros(n)]
        s.life = np.r_[s.life, life]; s.kind = np.r_[s.kind, np.full(n, kind)]; s.size0 = np.r_[s.size0, size]
    def step(s, t, dt):
        if t >= T_IGN:
            L = lift(t); noz = np.array([0, BASE + L + 0.5, 0])
            power = min(1.0, (t - T_IGN) / 2.2)
            nf = int(20 + 70 * power)
            ang = rng.uniform(0, 2*math.pi, nf); rr = rng.uniform(0, 2.4, nf)
            pos = noz + np.c_[rr*np.cos(ang), rng.uniform(-0.5, 0.5, nf), rr*np.sin(ang)]
            vel = np.c_[rr*np.cos(ang)*1.5, -rng.uniform(25, 45, nf) * (0.4 + 0.6*power), rr*np.sin(ang)*1.5]
            s.emit(nf, pos, vel, rng.uniform(0.35, 0.8, nf), 0, rng.uniform(0.9, 1.6, nf))
            if L > 15:  # smoke trail behind the rocket
                nt = 12
                s.emit(nt, noz + rng.normal(0, 1.2, (nt, 3)), rng.normal(0, 2, (nt, 3)) - [0, 6, 0],
                       rng.uniform(2.5, 4, nt), 1, rng.uniform(1.0, 2.0, nt))
        if len(s.p) == 0: return
        s.age += dt
        s.p += s.v * dt
        fl = s.kind == 0
        # flame hitting the pad -> spreads out as smoke
        hit = fl & (s.p[:, 1] < 3.0)
        if hit.any():
            k = hit.sum()
            a = rng.uniform(0, 2*math.pi, k); sp = rng.uniform(14, 30, k)
            s.v[hit] = np.c_[sp*np.cos(a), rng.uniform(2, 7, k), sp*np.sin(a)]
            s.p[hit, 1] = 3.0
            s.kind[hit] = 1; s.age[hit] = 0; s.life[hit] = rng.uniform(2.5, 4.5, k)
            s.size0[hit] = rng.uniform(1.4, 2.6, k)
        sm = s.kind == 1
        s.v[sm] *= (1 - 1.6 * dt)
        s.v[sm, 1] += 3.0 * dt
        keep = s.age < s.life
        for n in ("p", "v", "age", "life", "kind", "size0"):
            setattr(s, n, getattr(s, n)[keep])
    def instances(s):
        if len(s.p) == 0: return np.zeros((0, 8), np.float32)
        r = np.clip(s.age / s.life, 0, 1)
        size = np.where(s.kind == 0, s.size0 * (1 - 0.6*r), s.size0 * (1 + 2.2*r) * np.minimum(1, (1 - r) * 4))
        flame = np.stack([np.ones_like(r), 0.92 - 0.55*r, 0.45 - 0.42*r], 1)
        smoke = np.stack([1.0 - 0.06*r, 0.99 - 0.06*r, 0.98 - 0.05*r], 1)
        col = np.where(s.kind[:, None] == 0, flame, smoke)
        emis = np.where(s.kind == 0, 1.0, 0.0)
        return np.c_[s.p, size, col, emis].astype(np.float32)

# ------------------------------------------------------------------ camera
def smooth(a, b, x):
    x = min(max((x - a) / (b - a), 0), 1); return x * x * (3 - 2 * x)
AZ_END = math.radians(-35)
def camera(t):
    k = smooth(0, 20.5, t)
    az = AZ_END - math.radians(250) * (1 - k) ** 1.4 + math.radians(4) * t / 30
    el = math.radians(36 - 26 * k)
    D = 128 - 50 * k
    L = lift(t)
    ty = 14 + 8 * k + 0.78 * L
    el += math.radians(10) * smooth(T_LIFT, 29, t)
    tgt = np.array([0, ty, 0])
    eye = tgt + D * np.array([math.sin(az)*math.cos(el), math.sin(el), math.cos(az)*math.cos(el)])
    eye[1] = max(eye[1], 2.5)
    return eye, tgt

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

LDIR = np.array([-0.62, 0.62, 0.48]); LDIR /= np.linalg.norm(LDIR)
light_vp = ortho(-75, 75, -75, 75, 1, 700) @ look_at(LDIR * 320, np.array([0, 10, 0]))
proj = persp(math.radians(44), W / H, 1.0, 40000.0)

# ------------------------------------------------------------------ GL
ctx = moderngl.create_standalone_context(backend="egl")
faces = []
for ax in range(3):
    for sg in (-1, 1):
        n = np.zeros(3); n[ax] = sg; a, b = [i for i in range(3) if i != ax]
        q = []
        for (ua, ub) in ((-1,-1),(1,-1),(1,1),(-1,-1),(1,1),(-1,1)):
            p = np.zeros(3); p[ax] = sg*0.5; p[a] = ua*0.5; p[b] = ub*0.5; q.append(p)
        if np.dot(np.cross(q[1]-q[0], q[2]-q[0]), n) < 0:
            q = [q[0], q[2], q[1], q[3], q[5], q[4]]
        faces += [np.r_[p, n] for p in q]
cube = ctx.buffer(np.array(faces, np.float32).tobytes())

COMMON = """
uniform sampler2D shadow; uniform vec3 ldir; uniform vec3 eye;
uniform vec3 flamepos; uniform float flamek;
vec3 lin(vec3 c){ return pow(c, vec3(2.2)); }
float shad(vec4 lp){
  vec3 p = lp.xyz/lp.w*0.5+0.5;
  if (any(lessThan(p.xy, vec2(0.0))) || any(greaterThan(p.xy, vec2(1.0))) || p.z > 1.0) return 1.0;
  vec2 ts = 1.0/vec2(textureSize(shadow,0)); float s = 0.0;
  for(int i=-2;i<=2;i++) for(int j=-2;j<=2;j++)
    s += (p.z - 0.0012 > texture(shadow, p.xy + vec2(i,j)*ts*1.6).r) ? 0.0 : 1.0;
  return s/25.0;
}
vec3 horizon = vec3(0.99,0.84,0.72);
vec3 skycol(vec3 d){
  float y = clamp(d.y, -0.2, 1.0);
  vec3 top = vec3(0.30,0.52,0.86), mid = vec3(0.62,0.74,0.93);
  vec3 c = mix(horizon, mid, smoothstep(0.0, 0.18, y));
  return mix(c, top, smoothstep(0.18, 0.75, y));
}
vec3 shade(vec3 albedo, vec3 n, vec3 w, vec4 lp, float ao){
  vec3 a = lin(albedo);
  float d = max(dot(n, ldir), 0.0) * shad(lp);
  vec3 sun = vec3(1.0,0.90,0.78) * 1.9 * d;
  vec3 amb = mix(vec3(0.55,0.45,0.40), vec3(0.45,0.55,0.75), n.y*0.5+0.5) * 0.75 * ao;
  vec3 fl = vec3(1.0,0.55,0.2) * flamek * 90.0 / (1.0 + dot(w-flamepos, w-flamepos)*0.25)
            * max(dot(n, normalize(flamepos - w)), 0.0);
  vec3 c = a * (sun + amb + fl);
  float fog = smoothstep(160.0, 700.0, length(w - eye));
  return mix(c, lin(horizon), fog);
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
in vec3 in_pos; in vec3 in_nrm;
in vec3 i_start; in vec3 i_tgt; in float i_ts; in vec3 i_col; in float i_grp; in float i_ao; in vec3 i_axis;
uniform float t; uniform float fly; uniform float lift; uniform vec3 shk; uniform mat4 vp; uniform mat4 lvp;
out vec3 v_col; out vec3 v_loc; out vec4 v_lp; out vec3 v_w; out float v_ao;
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
  float ang = 3.14159*(1.0 - cos(3.14159*s));
  mat3 R = rot(i_axis, ang);
  if (i_grp > 0.5) p += vec3(0.0, lift, 0.0) + shk;
  vec3 w = R*in_pos + p;
  r0 = R[0]; r1 = R[1]; r2 = R[2];
  v_loc = in_pos; v_col = i_col; v_w = w; v_lp = lvp*vec4(w,1.0);
  v_ao = mix(1.0, 1.0 - 0.55*smoothstep(0.25, 0.85, i_ao), step(1.0, s));
  gl_Position = vp*vec4(w,1.0);
}"""
VOX_FS = "#version 330\n" + COMMON + """
in vec3 v_col; in vec3 v_loc; in vec4 v_lp; in vec3 v_w; in float v_ao;
flat in vec3 r0; flat in vec3 r1; flat in vec3 r2;
out vec4 f;
void main(){
  float b = 0.13;
  vec3 q = v_loc; vec3 inner = clamp(q, vec3(-0.5+b), vec3(0.5-b));
  vec3 nl = normalize(q - inner + 1e-5*sign(q));
  vec3 n = normalize(mat3(r0, r1, r2) * nl);
  float edge = smoothstep(0.30, 0.5, length(q - inner)/b*0.5);
  vec3 c = shade(v_col, n, v_w, v_lp, v_ao * (1.0 - 0.10*edge));
  f = vec4(tonemap(c), 1.0);
}"""
SH_VS = VOX_VS.replace("gl_Position = vp*vec4(w,1.0);", "gl_Position = lvp*vec4(w,1.0);")
SH_FS = "#version 330\nflat in vec3 r0; flat in vec3 r1; flat in vec3 r2; in vec3 v_col; void main(){}"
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
  vec3 c = mix(lit, lin(v_col)*3.2, v_em);
  f = vec4(tonemap(c), 1.0);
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
  vec3 alb = mix(vec3(0.93,0.84,0.76), vec3(0.86,0.76,0.69), line*0.6);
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

vprog = ctx.program(vertex_shader=VOX_VS, fragment_shader=VOX_FS)
sprog = ctx.program(vertex_shader=SH_VS, fragment_shader=SH_FS)
pprog = ctx.program(vertex_shader=PART_VS, fragment_shader=PART_FS)
fprog = ctx.program(vertex_shader=FLOOR_VS, fragment_shader=FLOOR_FS)
kprog = ctx.program(vertex_shader=SKY_VS, fragment_shader=SKY_FS)

inst = np.c_[start, target, ts, cols, grp, ao, spin_axis].astype(np.float32)
ibuf = ctx.buffer(inst.tobytes())
ifmt = (ibuf, "3f 3f 1f 3f 1f 1f 3f/i", "i_start", "i_tgt", "i_ts", "i_col", "i_grp", "i_ao", "i_axis")
vvao = ctx.vertex_array(vprog, [(cube, "3f 3f", "in_pos", "in_nrm"), ifmt], skip_errors=True)
svao = ctx.vertex_array(sprog, [(cube, "3f 3f", "in_pos", "in_nrm"), ifmt], skip_errors=True)
PMAX = 20000
pbuf = ctx.buffer(reserve=PMAX * 32)
pvao = ctx.vertex_array(pprog, [(cube, "3f 3f", "in_pos", "in_nrm"), (pbuf, "3f 1f 3f 1f/i", "i_p", "i_size", "i_col", "i_em")])
G = 5000.0
fvao = ctx.vertex_array(fprog, [(ctx.buffer(np.array([[-G,0,-G],[G,0,G],[G,0,-G],[-G,0,-G],[-G,0,G],[G,0,G]], np.float32).tobytes()), "3f", "in_pos")])
kvao = ctx.vertex_array(kprog, [(ctx.buffer(np.array([[-1,-1],[1,-1],[1,1],[-1,-1],[1,1],[-1,1]], np.float32).tobytes()), "2f", "in_xy")])

SM = 4096
stex = ctx.depth_texture((SM, SM)); stex.filter = (moderngl.LINEAR, moderngl.LINEAR); stex.compare_func = ""
sfbo = ctx.framebuffer(depth_attachment=stex)
mfbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((W, H), 4, samples=4)],
                       depth_attachment=ctx.depth_renderbuffer((W, H), samples=4))
rfbo = ctx.framebuffer(color_attachments=[ctx.renderbuffer((W, H), 4)])

def setu(p, name, val):
    if name in p:
        if isinstance(val, bytes): p[name].write(val)
        else: p[name].value = val
for p in (vprog, sprog, pprog, fprog, kprog):
    setu(p, "lvp", m32(light_vp)); setu(p, "ldir", tuple(LDIR)); setu(p, "shadow", 0)
    setu(p, "fly", FLY)

# ------------------------------------------------------------------ text
FONT = next((f for f in ("/usr/share/fonts/truetype/google-fonts/Poppins-Bold.ttf", __import__("os").path.join(__import__("os").path.dirname(__import__("os").path.abspath(__file__)), "..", "fonts", "Inter-Bold.otf")) if __import__("os").path.exists(f)))
def text_img(txt, size):
    f = ImageFont.truetype(FONT, size); sw = max(4, size // 9)
    bb = f.getbbox(txt, stroke_width=sw)
    im = Image.new("RGBA", (bb[2]-bb[0]+60, bb[3]-bb[1]+60), (0, 0, 0, 0))
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).text((30-bb[0], 38-bb[1]), txt, font=f, fill=(0, 0, 0, 90), stroke_width=sw, stroke_fill=(0, 0, 0, 90))
    ImageDraw.Draw(im).text((30-bb[0], 30-bb[1]), txt, font=f, fill=(255, 255, 255, 255), stroke_width=sw, stroke_fill=(28, 30, 40, 255))
    return Image.alpha_composite(sh, im)
TITLE = [text_img("WHAT WILL IT", 96), text_img("BECOME?", 132)]
REVEAL = text_img("ROCKET!", 200)

def paste(frame, img, cx, cy, sc, a):
    if a <= 0: return
    w2, h2 = max(1, int(img.width*sc)), max(1, int(img.height*sc))
    arr = np.asarray(img.resize((w2, h2), Image.LANCZOS), np.float32) / 255
    x0, y0 = cx - w2//2, cy - h2//2
    xa, ya, xb, yb = max(x0, 0), max(y0, 0), min(x0+w2, W), min(y0+h2, H)
    sub = arr[ya-y0:yb-y0, xa-x0:xb-x0]; al = sub[..., 3:4] * a
    reg = frame[ya:yb, xa:xb].astype(np.float32) / 255
    frame[ya:yb, xa:xb] = ((reg*(1-al) + sub[..., :3]*al) * 255).astype(np.uint8)

def pop(u):  # scale curve for pop-in
    if u <= 0: return 0
    return 1 + 0.25*math.exp(-7*u)*math.sin(16*u + 0.6) if u > 0.1 else u/0.1 * 1.15

def overlay(fr, t):
    if t < 3.6:
        out = 1 - smooth(3.0, 3.6, t)
        paste(fr, TITLE[0], W//2, 250, pop(t - 0.15) or 0.01, out * min(1, (t-0.15)*8))
        paste(fr, TITLE[1], W//2, 380, pop(t - 0.45) or 0.01, out * min(1, (t-0.45)*8))
    if t >= T_TEXT:
        u = t - T_TEXT
        paste(fr, REVEAL, W//2, 330, pop(u) or 0.01, min(1, u*8))
    return fr

# ------------------------------------------------------------------ render
parts = Particles()
def render(t):
    eye, tgt = camera(t)
    vp = proj @ look_at(eye, tgt)
    L = lift(t); sk = shake(t)
    fk = 0.0 if t < T_IGN else min(1, (t - T_IGN) / 1.5) * (0.85 + 0.15*math.sin(t*40))
    fpos = (0, BASE + L - 1.5, 0)
    for p in (vprog, sprog, pprog, fprog, kprog):
        setu(p, "t", t); setu(p, "lift", L); setu(p, "shk", tuple(sk))
        setu(p, "vp", m32(vp)); setu(p, "eye", tuple(eye)); setu(p, "flamepos", fpos); setu(p, "flamek", fk)
    setu(kprog, "ivp", m32(np.linalg.inv(vp)))
    pi = parts.instances()[:PMAX]
    if len(pi): pbuf.write(pi.tobytes())
    # shadow
    ctx.enable(moderngl.DEPTH_TEST | moderngl.CULL_FACE)
    sfbo.use(); sfbo.clear(depth=1.0)
    svao.render(instances=N)
    # main
    mfbo.use(); mfbo.clear(0, 0, 0, 1)
    stex.use(0)
    ctx.disable(moderngl.CULL_FACE)
    ctx.depth_func = "<="
    kvao.render()
    fvao.render()
    ctx.enable(moderngl.CULL_FACE)
    vvao.render(instances=N)
    if len(pi): pvao.render(instances=len(pi))
    ctx.copy_framebuffer(rfbo, mfbo)
    fr = np.frombuffer(rfbo.read(components=3), np.uint8).reshape(H, W, 3)[::-1].copy()
    return overlay(fr, t)

# ------------------------------------------------------------------ audio
def audio(path):
    sr = 44100; n = int(sr*DUR); out = np.zeros(n); tt = np.arange(n)/sr
    noise = rng.standard_normal(n)
    # music: soft plucked arpeggio, builds over time
    notes = [261.6, 329.6, 392.0, 523.3, 392.0, 329.6, 293.7, 349.2, 440.0, 587.3, 440.0, 349.2]
    step = 0.25
    for i in range(int(T_IGN/step)):
        a = int(i*step*sr); fq = notes[i % len(notes)] * (1 if (i//24) % 2 == 0 else 1.122)
        L = int(0.6*sr); s = np.arange(min(L, n-a))/sr
        vol = 0.05 + 0.05*min(1, i*step/18)
        out[a:a+len(s)] += vol*np.exp(-s*6)*(np.sin(2*np.pi*fq*s) + 0.3*np.sin(4*np.pi*fq*s))
    # voxel landing ticks
    land = np.sort(ts + FLY)
    for k, tl in enumerate(land):
        a = int(tl*sr); L = int(0.04*sr)
        if a + L >= n: continue
        s = np.arange(L)/sr; fq = rng.uniform(1800, 2600) * (1 + 0.4*k/len(land))
        out[a:a+L] += 0.05*np.exp(-s*160)*np.sin(2*np.pi*fq*s)
    # ignition rumble + liftoff roar (low-passed noise)
    def lp(x, k):
        return np.convolve(x, np.ones(k)/k, "same")
    a = int(T_IGN*sr)
    env = np.zeros(n); seg = tt[a:] - T_IGN
    env[a:] = np.minimum(1, seg/2.4)**1.5 * (1 - 0.5*smooth_np(4.0, 8.6, seg))
    rumble = lp(lp(noise, 60), 30)
    rumble /= np.abs(rumble).max()
    crackle = lp(noise, 6) * (rng.random(n) < 0.02)
    out += 0.9*env*rumble + 0.25*env*crackle
    # reveal chime
    for j, fq in enumerate((523.3, 659.3, 784.0, 1046.5)):
        a = int((T_TEXT + j*0.08)*sr); s = tt[a:] - tt[a]
        out[a:] += 0.18*np.exp(-s*2.0)*(np.sin(2*np.pi*fq*s) + 0.2*np.sin(4*np.pi*fq*s))
    out *= np.minimum(1, (DUR - tt)/1.0)
    out = np.tanh(out / np.abs(out).max() * 1.4) * 0.9
    st = np.repeat((out*32767).astype(np.int16)[:, None], 2, 1)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(st.tobytes())
def smooth_np(a, b, x):
    x = np.clip((x-a)/(b-a), 0, 1); return x*x*(3-2*x)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("out"); ap.add_argument("--frames"); ap.add_argument("--stills")
    A = ap.parse_args()
    want = set(map(int, A.frames.split(","))) if A.frames else None
    if want is None:
        wav = A.out.replace(".mp4", ".wav"); tmp = A.out.replace(".mp4", ".tmp.mp4"); audio(wav)
        ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
            "-r", str(FPS), "-i", "-", "-i", wav, "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast",
            "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest", "-movflags", "+faststart", tmp],
            stdin=subprocess.PIPE)
    for fi in range(NFR):
        t = fi / FPS
        if want is None:
            ff.stdin.write(render(t).tobytes())
            if fi % 90 == 0: print("frame", fi, file=sys.stderr, flush=True)
        elif fi in want:
            Image.fromarray(render(t)).save(f"{A.stills}/r{fi:04d}.jpg", quality=90)
            if fi == max(want): break
        parts.step(t, 1 / FPS)
    if want is None:
        ff.stdin.close()
        if ff.wait() == 0: os.replace(tmp, A.out); print("done", file=sys.stderr)
