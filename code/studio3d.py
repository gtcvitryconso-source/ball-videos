#!/usr/bin/env python3
"""
Studio 3D « sobre » : rendu OpenGL headless (moderngl/EGL) + 3 jeux courts en 9:16.

Jeux :
  strings : chaque rebond accroche un fil ; traverser le fil d'une autre bille le coupe.
            La couleur qui garde le plus de fils gagne.
  cups    : jeu de bonneteau 3D. « Which cup? » puis réponse à la fin.
  grow    : la bille grossit à chaque rebond ; sortira-t-elle avant d'être trop grosse ?

Usage :
  python3 studio3d.py --game strings --seed 3 --out a.mp4
  python3 studio3d.py --game cups --batch 4 --outdir videos/
"""
import argparse, math, os, random, subprocess, tempfile, wave, json
import numpy as np
import moderngl
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
SR = 44100
FONT_BOLD = (lambda p: p if os.path.exists(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Inter-Bold.otf"))("/usr/share/fonts/opentype/inter/Inter-Bold.otf")
FONT_SEMI = (lambda p: p if os.path.exists(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Inter-SemiBold.otf"))("/usr/share/fonts/opentype/inter/Inter-SemiBold.otf")
FONT_MONO = (lambda p: p if os.path.exists(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "DejaVuSansMono-Bold.ttf"))("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf")

# palette sobre (linéaire, 0-1)
PAL = {
    "gold": (0.86, 0.66, 0.32), "lavender": (0.60, 0.50, 0.86), "sage": (0.34, 0.70, 0.58),
    "rose": (0.84, 0.50, 0.55), "pearl": (0.86, 0.87, 0.92), "steel": (0.42, 0.55, 0.75),
}
NAMES = {"gold": "GOLD", "lavender": "LAVENDER", "sage": "SAGE", "rose": "ROSE", "pearl": "PEARL", "steel": "BLUE"}
TXT = (242, 236, 226)
SUBTXT = (150, 160, 185)


def srgb(c):  # couleur linéaire -> 0-255 pour le texte
    return tuple(int(255 * min(1, max(0, v)) ** (1 / 1.15)) for v in c)


# ------------------------------------------------------------------ maths
def perspective(fovy, aspect, near, far):
    f = 1 / math.tan(math.radians(fovy) / 2)
    m = np.zeros((4, 4), "f4")
    m[0, 0] = f / aspect; m[1, 1] = f
    m[2, 2] = (far + near) / (near - far); m[2, 3] = 2 * far * near / (near - far); m[3, 2] = -1
    return m


def look_at(eye, target, up=(0, 1, 0)):
    eye, target, up = (np.array(a, "f4") for a in (eye, target, up))
    f = target - eye; f /= np.linalg.norm(f)
    s = np.cross(f, up); s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4, dtype="f4")
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def T(x, y, z):
    m = np.eye(4, dtype="f4"); m[:3, 3] = (x, y, z); return m


def S(s):
    m = np.eye(4, dtype="f4"); m[0, 0] = m[1, 1] = m[2, 2] = s; return m


def RZ(a):
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4, dtype="f4"); m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c; return m


def mb(m):
    return np.ascontiguousarray(m.T).astype("f4").tobytes()


# ------------------------------------------------------------------ maillages
def sphere_mesh(nu=48, nv=24):
    v = []
    for i in range(nv):
        for j in range(nu):
            q = []
            for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                th = math.pi * (i + di) / nv; ph = 2 * math.pi * (j + dj) / nu
                q.append((math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th)))
            for a, b, c in ((0, 1, 2), (0, 2, 3)):
                for k in (a, b, c):
                    v += [*q[k], *q[k]]
    return np.array(v, "f4")


def ring_mesh(r_in, r_out, depth, gap_half=0.0, n=360):
    v = []
    a0, a1 = gap_half, 2 * math.pi - gap_half
    angs = np.linspace(a0, a1, n)
    P = lambda r, a, z: (r * math.cos(a), r * math.sin(a), z)
    def tri(p, q, s, nr):
        for x in (p, q, s): v.extend([*x, *nr])
    rm = (r_in + r_out) / 2
    for k in range(n - 1):
        a, b = angs[k], angs[k + 1]
        m = (a + b) / 2
        # profil arrondi : face avant légèrement bombée via normales inclinées
        for (ra, rb, nz, rad) in ((r_in, rm, 0.75, -0.66), (rm, r_out, 0.75, 0.66)):
            nr = (rad * math.cos(m), rad * math.sin(m), nz)
            tri(P(ra, a, depth), P(rb, a, depth), P(rb, b, depth), nr)
            tri(P(ra, a, depth), P(rb, b, depth), P(ra, b, depth), nr)
        ni = (-math.cos(m), -math.sin(m), 0)
        tri(P(r_in, a, 0), P(r_in, b, 0), P(r_in, b, depth), ni)
        tri(P(r_in, a, 0), P(r_in, b, depth), P(r_in, a, depth), ni)
        no = (math.cos(m), math.sin(m), 0)
        tri(P(r_out, a, 0), P(r_out, b, depth), P(r_out, b, 0), no)
        tri(P(r_out, a, 0), P(r_out, a, depth), P(r_out, b, depth), no)
    if gap_half > 0:
        for a, sg in ((a0, -1), (a1, 1)):
            nc = (-math.sin(a) * sg, math.cos(a) * sg, 0)
            tri(P(r_in, a, 0), P(r_out, a, 0), P(r_out, a, depth), nc)
            tri(P(r_in, a, 0), P(r_out, a, depth), P(r_in, a, depth), nc)
    return np.array(v, "f4")


def cup_mesh(r_rim=0.62, r_top=0.46, h=1.25, n=64):
    """Gobelet retourné : ouverture en bas (z=0), fond en haut (z=h), avec rebord."""
    v = []
    def tri(p, q, s, n1, n2=None, n3=None):
        for x, nn in zip((p, q, s), (n1, n2 or n1, n3 or n1)): v.extend([*x, *nn])
    slope = (r_rim - r_top) / h
    for k in range(n):
        a, b = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        na = (math.cos(a), math.sin(a), slope); nb = (math.cos(b), math.sin(b), slope)
        pa0 = (r_rim * math.cos(a), r_rim * math.sin(a), 0.0); pb0 = (r_rim * math.cos(b), r_rim * math.sin(b), 0.0)
        pa1 = (r_top * math.cos(a), r_top * math.sin(a), h); pb1 = (r_top * math.cos(b), r_top * math.sin(b), h)
        tri(pa0, pb0, pb1, na, nb, nb); tri(pa0, pb1, pa1, na, nb, na)
        # intérieur (vu par l'ouverture)
        ia, ib = (-na[0], -na[1], -na[2]), (-nb[0], -nb[1], -nb[2])
        tri(pa0, pb1, pb0, ia, ib, ib); tri(pa0, pa1, pb1, ia, ia, ib)
        # fond
        tri((0, 0, h), pa1, pb1, (0, 0, 1))
        # rebord (anneau épais en bas)
        rr0, rr1, rh = r_rim + 0.0, r_rim + 0.05, 0.12
        qa0 = (rr1 * math.cos(a), rr1 * math.sin(a), 0.0); qb0 = (rr1 * math.cos(b), rr1 * math.sin(b), 0.0)
        qa1 = (rr1 * math.cos(a), rr1 * math.sin(a), rh); qb1 = (rr1 * math.cos(b), rr1 * math.sin(b), rh)
        n0a, n0b = (math.cos(a), math.sin(a), 0), (math.cos(b), math.sin(b), 0)
        tri(qa0, qb0, qb1, n0a, n0b, n0b); tri(qa0, qb1, qa1, n0a, n0b, n0a)
        ra1 = (rr0 * math.cos(a), rr0 * math.sin(a), rh + 0.0); rb1 = (rr0 * math.cos(b), rr0 * math.sin(b), rh)
        tri(qa1, qb1, rb1, (0, 0, 1)); tri(qa1, rb1, ra1, (0, 0, 1))
    return np.array(v, "f4")


def torus_mesh(R_in, tube, gap_half=0.0, n=360, m=24):
    """Anneau à section ronde (surface intérieure au rayon R_in), embouts arrondis si ouverture."""
    Rc = R_in + tube
    a0, a1 = gap_half, 2 * math.pi - gap_half
    angs = np.linspace(a0, a1, n)
    v = []
    def P(a, b):
        nx, ny, nz = math.cos(b) * math.cos(a), math.cos(b) * math.sin(a), math.sin(b)
        return ((Rc + tube * math.cos(b)) * math.cos(a), (Rc + tube * math.cos(b)) * math.sin(a), tube + tube * nz), (nx, ny, nz)
    for k in range(n - 1):
        for j in range(m):
            b0, b1 = 2 * math.pi * j / m, 2 * math.pi * (j + 1) / m
            q = [P(angs[k], b0), P(angs[k + 1], b0), P(angs[k + 1], b1), P(angs[k], b1)]
            for t in ((0, 1, 2), (0, 2, 3)):
                for i in t:
                    v.extend([*q[i][0], *q[i][1]])
    out = np.array(v, "f4")
    if gap_half > 0:  # embouts sphériques
        sp = sphere_mesh(24, 12).reshape(-1, 6).copy()
        caps = []
        for a in (a0, a1):
            c = sp.copy()
            c[:, :3] = c[:, :3] * tube + np.array([Rc * math.cos(a), Rc * math.sin(a), tube], "f4")
            caps.append(c.reshape(-1))
        out = np.concatenate([out] + caps)
    return out


def lathe(profile, n=72):
    """Révolution d'un profil [(r, z), ...] autour de z ; normales lissées."""
    pr = np.array(profile, "f4")
    tang = np.gradient(pr, axis=0)
    nr = np.stack([tang[:, 1], -tang[:, 0]], 1)
    nr /= np.linalg.norm(nr, axis=1, keepdims=True) + 1e-9
    v = []
    for k in range(n):
        a, b = 2 * math.pi * k / n, 2 * math.pi * (k + 1) / n
        for i in range(len(pr) - 1):
            q = []
            for (ii, ang) in ((i, a), (i, b), (i + 1, b), (i + 1, a)):
                r, z = pr[ii]; rn, zn = nr[ii]
                q.append(((r * math.cos(ang), r * math.sin(ang), z), (rn * math.cos(ang), rn * math.sin(ang), zn)))
            for t in ((0, 1, 2), (0, 2, 3)):
                for j in t:
                    v.extend([*q[j][0], *q[j][1]])
    return np.array(v, "f4")


def round_cup_mesh(r_rim=0.60, r_top=0.46, h=1.25, fil=0.16, lip=0.05):
    """Gobelet retourné aux bords arrondis : lèvre ronde en bas, congé arrondi en haut."""
    prof = []
    for k in range(17):  # lèvre : demi-cercle de l'intérieur vers l'extérieur, en passant par dessous
        th = math.pi + math.pi * k / 16
        prof.append((r_rim + lip * math.cos(th), lip + lip * math.sin(th)))
    wall = lambda z: r_rim + lip + (r_top - r_rim) * (z / h)
    for k in range(1, 17):  # paroi extérieure
        z = lip + (h - fil - lip) * k / 16
        prof.append((wall(z), z))
    rc, zc = prof[-1][0] - fil, h - fil
    for k in range(1, 13):  # congé arrondi du haut
        a_ = math.pi / 2 * k / 12
        prof.append((rc + fil * math.cos(a_), zc + fil * math.sin(a_)))
    for k in range(1, 6):
        prof.append((rc * (1 - k / 5), h))
    outer = lathe(prof)
    # paroi intérieure (vue par l'ouverture), parcourue de haut en bas pour une normale vers l'axe
    inner = lathe([(r_rim - lip + (r_top - r_rim) * (z / h), z) for z in np.linspace(h - 0.06, lip, 12)])
    return np.concatenate([outer, inner])


# ------------------------------------------------------------------ shaders
VS = """
#version 330
uniform mat4 mvp; uniform mat4 model;
in vec3 in_pos; in vec3 in_norm; out vec3 wpos; out vec3 wn;
void main(){ vec4 w=model*vec4(in_pos,1.0); wpos=w.xyz; wn=mat3(model)*in_norm; gl_Position=mvp*vec4(in_pos,1.0);}"""
FS_LIT = """
#version 330
uniform vec3 base; uniform vec3 emis; uniform vec3 cam; uniform float spec_k; uniform float metal; uniform float shin;
in vec3 wpos; in vec3 wn; out vec4 o;
void main(){
  vec3 n=normalize(wn); if(!gl_FrontFacing) n=-n; vec3 V=normalize(cam-wpos);
  vec3 L1=normalize(vec3(-0.5,0.55,0.8)); vec3 L2=normalize(vec3(0.7,-0.2,0.45));
  float d=max(dot(n,L1),0.0)*0.85+max(dot(n,L2),0.0)*0.22+0.10;
  vec3 Hh=normalize(L1+V); float s=pow(max(dot(n,Hh),0.0),shin)*spec_k;
  vec3 Hh2=normalize(L2+V); s+=pow(max(dot(n,Hh2),0.0),shin*0.5)*spec_k*0.25;
  float rim=pow(1.0-max(dot(n,V),0.0),3.0);
  vec3 sc=mix(vec3(1.0),base*1.4,metal);
  vec3 c=base*d*(1.0-metal*0.5) + sc*s + emis + rim*base*0.35;
  o=vec4(c,1.0);}"""
FS_PLATE = """
#version 330
uniform vec3 bg_a; uniform vec3 bg_b; uniform vec2 center; uniform float R; uniform vec3 ring_tint;
uniform int n_sh; uniform vec4 sh[24]; uniform vec2 sh_off; uniform float table;
in vec3 wpos; in vec3 wn; out vec4 o;
void main(){
  vec2 p=wpos.xy; float r=length(p-center);
  vec3 c=mix(bg_b,bg_a,smoothstep(0.0,14.0,r));
  c+=ring_tint*0.025*exp(-r*r/(R*R*0.8))*(1.0-table);
  if(table>0.5){ c=mix(bg_b*1.05,bg_a,smoothstep(0.0,9.0,length((p-center)*vec2(1.0,1.6)))); }
  float shade=1.0;
  for(int i=0;i<n_sh;i++){ vec2 sp=sh[i].xy+sh_off*sh[i].z; float d=length(p-sp);
     shade*=mix(0.35,1.0,smoothstep(sh[i].w*0.45,sh[i].w*1.5,d)); }
  o=vec4(c*shade,1.0);}"""
VS_FLAT = """
#version 330
uniform mat4 vp; in vec3 in_pos; in vec4 in_col; out vec4 col;
void main(){ col=in_col; gl_Position=vp*vec4(in_pos,1.0);}"""
FS_FLAT = """
#version 330
in vec4 col; out vec4 o; void main(){ o=col; }"""
VS_Q = """
#version 330
in vec2 in_pos; out vec2 uv; void main(){ uv=in_pos*0.5+0.5; gl_Position=vec4(in_pos,0.0,1.0);}"""
FS_BRIGHT = """
#version 330
uniform sampler2D tex; in vec2 uv; out vec4 o;
void main(){ vec3 c=texture(tex,uv).rgb; float l=max(max(c.r,c.g),c.b); o=vec4(c*smoothstep(0.85,1.6,l),1.0);}"""
FS_BLUR = """
#version 330
uniform sampler2D tex; uniform vec2 dir; in vec2 uv; out vec4 o;
void main(){ float w[5]=float[](0.227,0.194,0.121,0.054,0.016); vec3 c=texture(tex,uv).rgb*w[0];
 for(int i=1;i<5;i++){ c+=texture(tex,uv+dir*float(i)).rgb*w[i]; c+=texture(tex,uv-dir*float(i)).rgb*w[i]; }
 o=vec4(c,1.0);}"""
FS_COMP = """
#version 330
uniform sampler2D scene; uniform sampler2D bl; uniform float strength; in vec2 uv; out vec4 o;
vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14),0.0,1.0);}
void main(){ vec3 c=texture(scene,uv).rgb + strength*texture(bl,uv).rgb;
 vec2 q=uv-0.5; c*=1.0-dot(q,q)*0.7;
 o=vec4(pow(aces(c*1.05),vec3(1.0/2.2)),1.0);}"""


class Renderer:
    def __init__(self):
        ctx = self.ctx = moderngl.create_standalone_context(backend="egl")
        self.lit = ctx.program(vertex_shader=VS, fragment_shader=FS_LIT)
        self.plate = ctx.program(vertex_shader=VS, fragment_shader=FS_PLATE)
        self.flat = ctx.program(vertex_shader=VS_FLAT, fragment_shader=FS_FLAT)
        self.bright = ctx.program(vertex_shader=VS_Q, fragment_shader=FS_BRIGHT)
        self.blur = ctx.program(vertex_shader=VS_Q, fragment_shader=FS_BLUR)
        self.comp = ctx.program(vertex_shader=VS_Q, fragment_shader=FS_COMP)
        qb = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1], "f4").tobytes())
        self.qv = {k: ctx.vertex_array(p, [(qb, "2f", "in_pos")]) for k, p in
                   (("bright", self.bright), ("blur", self.blur), ("comp", self.comp))}
        self.meshes = {}
        self.add_mesh("sphere", sphere_mesh())
        self.add_mesh("sphere_lo", sphere_mesh(14, 7))
        Sz = 60.0
        pl = np.array([-Sz, -Sz, 0, 0, 0, 1, Sz, -Sz, 0, 0, 0, 1, Sz, Sz, 0, 0, 0, 1,
                       -Sz, -Sz, 0, 0, 0, 1, Sz, Sz, 0, 0, 0, 1, -Sz, Sz, 0, 0, 0, 1], "f4")
        self.plate_vao = ctx.vertex_array(self.plate, [(ctx.buffer(pl.tobytes()), "3f 3f", "in_pos", "in_norm")])
        self.line_buf = ctx.buffer(reserve=4 * 7 * 6 * 6000, dynamic=True)
        self.line_vao = ctx.vertex_array(self.flat, [(self.line_buf, "3f 4f", "in_pos", "in_col")])
        self.ms_fbo = ctx.framebuffer([ctx.renderbuffer((W, H), 4, samples=4, dtype="f2")],
                                      ctx.depth_renderbuffer((W, H), samples=4))
        self.scene_tex = ctx.texture((W, H), 4, dtype="f2")
        self.scene_fbo = ctx.framebuffer([self.scene_tex])
        def mk(w, h):
            t = ctx.texture((w, h), 4, dtype="f2"); t.repeat_x = t.repeat_y = False
            return t, ctx.framebuffer([t])
        self.bl = [mk(W // 3, H // 3) for _ in range(2)]
        self.out_fbo = ctx.framebuffer([ctx.texture((W, H), 3)])

    def add_mesh(self, name, data):
        self.meshes[name] = self.ctx.vertex_array(self.lit, [(self.ctx.buffer(data.tobytes()), "3f 3f", "in_pos", "in_norm")])

    def render(self, sc, eye, target, fov=30.0, bloom=0.35):
        ctx = self.ctx
        vp = perspective(fov, W / H, 1.0, 250.0) @ look_at(eye, target)
        self.ms_fbo.use(); ctx.viewport = (0, 0, W, H)
        ctx.clear(*sc["bg_a"], 1.0); ctx.enable(moderngl.DEPTH_TEST)
        p = self.plate
        p["mvp"].write(mb(vp)); p["model"].write(mb(np.eye(4, dtype="f4")))
        p["bg_a"].value, p["bg_b"].value = sc["bg_a"], sc["bg_b"]
        p["center"].value = sc.get("center", (0.0, 0.0)); p["R"].value = sc.get("R", 4.0)
        p["ring_tint"].value = sc.get("ring_tint", (0, 0, 0)); p["table"].value = sc.get("table", 0.0)
        sh = sc.get("shadows", [])[:24]
        p["n_sh"].value = len(sh)
        if sh:
            arr = np.zeros((24, 4), "f4"); arr[:len(sh)] = sh
            p["sh"].write(arr.tobytes())
        p["sh_off"].value = sc.get("sh_off", (0.35, -0.4))
        self.plate_vao.render()
        lp = self.lit
        lp["cam"].value = tuple(eye)
        for (mesh, model, base, emis, spec, metal, shin) in sc["objects"]:
            lp["mvp"].write(mb(vp @ model)); lp["model"].write(mb(model))
            lp["base"].value, lp["emis"].value = tuple(base), tuple(emis)
            lp["spec_k"].value, lp["metal"].value, lp["shin"].value = spec, metal, shin
            self.meshes[mesh].render()
        lines = sc.get("lines")
        if lines is not None and len(lines):
            ctx.enable(moderngl.BLEND); ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
            ctx.depth_mask = False
            data = lines.astype("f4").tobytes()
            if len(data) > self.line_buf.size:
                self.line_buf.orphan(len(data))
            self.line_buf.write(data)
            self.flat["vp"].write(mb(vp))
            self.line_vao.render(vertices=len(lines))
            ctx.depth_mask = True; ctx.disable(moderngl.BLEND)
        ctx.disable(moderngl.DEPTH_TEST)
        ctx.copy_framebuffer(self.scene_fbo, self.ms_fbo)
        (ta, fa), (tb, fb) = self.bl
        fa.use(); ctx.viewport = (0, 0, W // 3, H // 3)
        self.scene_tex.use(0); self.bright["tex"].value = 0; self.qv["bright"].render()
        for _ in range(3):
            fb.use(); ta.use(0); self.blur["tex"].value = 0; self.blur["dir"].value = (1.6 / (W // 3), 0); self.qv["blur"].render()
            fa.use(); tb.use(0); self.blur["dir"].value = (0, 1.6 / (H // 3)); self.qv["blur"].render()
        self.out_fbo.use(); ctx.viewport = (0, 0, W, H)
        self.scene_tex.use(0); ta.use(1)
        self.comp["scene"].value, self.comp["bl"].value, self.comp["strength"].value = 0, 1, bloom
        self.qv["comp"].render()
        return np.frombuffer(self.out_fbo.read(components=3), np.uint8).reshape(H, W, 3)[::-1].copy()


def line_quads(segs, width):
    """segs: (N, 2, 3) points, cols: couleur RGBA par segment -> triangles dans le plan xy."""
    if len(segs) == 0:
        return np.zeros((0, 7), "f4")
    p0, p1, col = segs["a"], segs["b"], segs["c"]
    d = p1[:, :2] - p0[:, :2]
    L = np.linalg.norm(d, axis=1, keepdims=True) + 1e-6
    nrm = np.concatenate([-d[:, 1:2], d[:, 0:1]], 1) / L * width / 2
    off = np.concatenate([nrm, np.zeros((len(d), 1))], 1)
    a, b, c, e = p0 - off, p0 + off, p1 + off, p1 - off
    tris = np.stack([a, b, c, a, c, e], 1)  # (N,6,3)
    cols = np.repeat(col[:, None, :], 6, 1)
    return np.concatenate([tris, cols], 2).reshape(-1, 7)


# ------------------------------------------------------------------ textes / HUD
_fonts = {}
def F(path, size):
    k = (path, size)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(path, size)
    return _fonts[k]


def text_layer(items, shadow=True):
    """items: (texte, police, couleur, y, x|None). -> (rgb premultiplié, alpha) float."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for it in items:
        txt, fnt, col, y = it[:4]
        x = it[4] if len(it) > 4 and it[4] is not None else (W - d.textlength(txt, font=fnt)) / 2
        d.text((x, y), txt, font=fnt, fill=(*col, 255))
    a = np.array(img).astype("f4") / 255
    rgb = a[..., :3] * a[..., 3:4]
    al = a[..., 3:4]
    if shadow:
        sh = np.array(img.filter(ImageFilter.GaussianBlur(10))).astype("f4")[..., 3:4] / 255 * 0.6
        al_tot = np.clip(al + sh * (1 - al), 0, 1)
        return rgb, al_tot
    return rgb, al


def blend(frame, layer, y0=0, y1=H):
    rgb, al = layer
    f = frame[y0:y1].astype("f4") / 255
    frame[y0:y1] = (np.clip(f * (1 - al[y0:y1]) + rgb[y0:y1], 0, 1) * 255).astype(np.uint8)


def fmt_time(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


# ------------------------------------------------------------------ audio
class Audio:
    def __init__(self, dur):
        self.buf = np.zeros(int((dur + 3) * SR), "f4")
        self.dur = dur
    def tone(self, t, f, L, amp, decay, harm=0.2):
        st = int(t * SR); tt = np.arange(int(L * SR)) / SR
        w = (np.sin(2 * np.pi * f * tt) + harm * np.sin(4 * np.pi * f * tt) + 0.08 * np.sin(6 * np.pi * f * tt)) * np.exp(-tt * decay) * amp
        e = min(len(w), len(self.buf) - st)
        if e > 0: self.buf[st:st + e] += w[:e]
    def noise(self, t, L, amp, decay, lp=0.0, seed=0):
        st = int(t * SR); n = int(L * SR)
        x = np.random.default_rng(seed).normal(0, 1, n).astype("f4")
        if lp > 0:  # passe-bas simple
            k = int(lp); x = np.convolve(x, np.ones(k) / k, "same")
        x *= np.exp(-np.arange(n) / SR * decay) * amp
        e = min(n, len(self.buf) - st)
        if e > 0: self.buf[st:st + e] += x[:e]
    def save(self, path):
        out = self.buf[:int(self.dur * SR)]
        pk = np.max(np.abs(out)) or 1
        out = np.tanh(out / pk * 1.1) * 0.8
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((out * 32767).astype(np.int16).tobytes())


SCALE = [261.63, 293.66, 329.63, 392.0, 440.0, 523.25, 587.33, 659.25, 783.99, 880.0]


# ------------------------------------------------------------------ jeu 1 : strings
class Strings:
    """Billes en rebond ; chaque impact sur l'anneau crée un fil (ancre -> bille)."""
    def __init__(self, cfg):
        self.cfg = cfg
        self.rng = random.Random(cfg["seed"])
        self.R = cfg["R"]; self.r = cfg["ball_r"]
        self.balls = []
        n = len(cfg["colors"])
        for i, cname in enumerate(cfg["colors"]):
            a = 2 * math.pi * i / n + self.rng.uniform(-0.3, 0.3)
            va = self.rng.uniform(0, 2 * math.pi)
            sp = cfg["speed"]
            self.balls.append(dict(x=1.6 * math.cos(a), y=1.6 * math.sin(a), vx=sp * math.cos(va), vy=sp * math.sin(va),
                                   c=cname, anchors=[], cut=0))
        self.t = 0.0
        self.events = []
        self.snaps = []  # (x, y, t, couleur) pour l'effet de coupure
        self.done = False

    def step(self, dt):
        c = self.cfg; R, r = self.R, self.r
        damp = math.exp(-14.0 * dt) if self.done else 1.0   # temps écoulé : les billes s'arrêtent net
        for b in self.balls:
            if self.done:
                b["vx"] *= damp; b["vy"] *= damp
            else:
                b["vy"] -= c["g"] * dt
            b["x"] += b["vx"] * dt; b["y"] += b["vy"] * dt
            d = math.hypot(b["x"], b["y"])
            if d + r >= R:
                nx, ny = b["x"] / d, b["y"] / d
                vn = b["vx"] * nx + b["vy"] * ny
                if vn > 0:
                    b["vx"] -= 2 * vn * nx; b["vy"] -= 2 * vn * ny
                    sp = math.hypot(b["vx"], b["vy"])
                    if sp < c["speed_min"] and not self.done:
                        b["vx"] *= c["speed_min"] / sp; b["vy"] *= c["speed_min"] / sp
                    j = self.rng.uniform(-0.06, 0.06)
                    cj, sj = math.cos(j), math.sin(j)
                    b["vx"], b["vy"] = b["vx"] * cj - b["vy"] * sj, b["vx"] * sj + b["vy"] * cj
                    if not self.done:
                        b["anchors"].append((nx * R, ny * R))
                        self.events.append((self.t, "hit", self.balls.index(b), len(b["anchors"])))
                k = (R - r - 1e-3) / d
                b["x"] *= k; b["y"] *= k
        # collisions entre billes
        for i in range(len(self.balls)):
            for j in range(i + 1, len(self.balls)):
                a, b = self.balls[i], self.balls[j]
                dx, dy = b["x"] - a["x"], b["y"] - a["y"]; d = math.hypot(dx, dy)
                if 0 < d < 2 * r:
                    nx, ny = dx / d, dy / d
                    rel = (a["vx"] - b["vx"]) * nx + (a["vy"] - b["vy"]) * ny
                    if rel > 0:
                        a["vx"] -= rel * nx; a["vy"] -= rel * ny; b["vx"] += rel * nx; b["vy"] += rel * ny
                    ov = (2 * r - d) / 2
                    a["x"] -= nx * ov; a["y"] -= ny * ov; b["x"] += nx * ov; b["y"] += ny * ov
        # coupures : une bille qui touche le fil d'une autre le coupe
        if not self.done:
            for bi, b in enumerate(self.balls):
                for oi, o in enumerate(self.balls):
                    if oi == bi or not o["anchors"]:
                        continue
                    A = np.array(o["anchors"]); P = np.array([o["x"], o["y"]]); Q = np.array([b["x"], b["y"]])
                    AP = P - A; L2 = (AP ** 2).sum(1) + 1e-9
                    tmax = np.clip(1 - 1.05 * r / np.sqrt(L2), 0, 1)  # tout le fil sauf la partie cachée dans sa bille
                    tpar = np.clip(((Q - A) * AP).sum(1) / L2, 0, tmax)
                    proj = A + AP * tpar[:, None]
                    dist = np.linalg.norm(proj - Q, axis=1)
                    hit = np.where(dist < r * 0.9)[0]
                    if len(hit):  # chaque fil touché est coupé, sans exception
                        for h in hit:
                            self.snaps.append(dict(A=tuple(A[h]), C=(proj[h][0], proj[h][1]), owner=oi, thief=bi, t=self.t, c=o["c"],
                                                   sparks=[(self.rng.uniform(0, 6.283), self.rng.uniform(1.5, 4.0))
                                                           for _ in range((min(16, 3 * len(hit)) if len(hit) >= 3 else 0) if self.cfg.get("rule") == "steal" else 14)]))
                        o["last_lost"] = self.t
                        hs = set(hit.tolist())
                        if self.cfg.get("rule") == "steal":  # le fil touché change de camp
                            b["anchors"] += [a_ for k, a_ in enumerate(o["anchors"]) if k in hs]
                            b["last_gain"] = self.t
                        o["anchors"] = [a_ for k, a_ in enumerate(o["anchors"]) if k not in hs]
                        b["cut"] += len(hit)
                        o["lost_n"] = len(hit); b["gain_n"] = len(hit)
                        if self.cfg.get("rule") == "steal" and len(hit) < 3:  # petits vols : pas d'indicateur
                            o["last_lost"] = o.get("_prev_lost", -9); b["last_gain"] = b.get("_prev_gain", -9)
                        else:
                            o["_prev_lost"] = o.get("last_lost", -9); b["_prev_gain"] = b.get("last_gain", -9)
                        self.events.append((self.t, "snap", oi, len(hit)))
        self.t += dt
        self.snaps = [s for s in self.snaps if self.t - s["t"] < 0.7]


def run_strings(cfg, rr, sink):
    g = Strings(cfg)
    R = cfg["R"]
    rr.add_mesh("ring", torus_mesh(R, 0.1))
    title = text_layer([(cfg["title"], F(FONT_BOLD, 66), TXT, 175),
                        (cfg["subtitle"], F(FONT_SEMI, 31), SUBTXT, 262)])
    dt = 1 / FPS / 8
    play = cfg["play_time"]
    res = None
    end_t = None
    frames = 0
    fin_n = fin_done = 0; FIN0 = FIN_D = 0.0
    while True:
        for _ in range(8):
            g.step(dt)
        if not g.done and g.t >= play:
            g.done, end_t = True, g.t
            counts = [len(b["anchors"]) for b in g.balls]
            best = max(counts)
            winners = [b for b in g.balls if len(b["anchors"]) == best]
            if len(winners) > 1:
                res = ("DRAW!", TXT)
            else:
                res = (f"{NAMES[winners[0]['c']]} WINS!", srgb(PAL[winners[0]["c"]]))
            g.events.append((g.t, "end", 0, 0))
            # finale : les fils des perdants cassent un par un jusqu'à zéro
            fin_q = []
            if len(winners) == 1:
                for oi, o in enumerate(g.balls):
                    if o is not winners[0]:
                        for a_ in o["anchors"]:
                            fin_q.append((oi, a_))
                g.rng.shuffle(fin_q)
            FIN0, FIN_D = 0.35, min(1.6, 0.03 * len(fin_q) + 0.4)
            fin_n = len(fin_q); fin_done = 0
        if g.done and end_t is not None and fin_done < fin_n:
            want = int(fin_n * min(1.0, max(0.0, (g.t - end_t - FIN0) / FIN_D)))
            while fin_done < want:
                oi, a_ = fin_q[fin_done]; o = g.balls[oi]
                if a_ in o["anchors"]:
                    o["anchors"].remove(a_)
                mx, my = (a_[0] + o["x"]) / 2, (a_[1] + o["y"]) / 2
                g.snaps.append(dict(A=a_, C=(mx, my), owner=oi, thief=oi, t=g.t, c=o["c"], fin=True,
                                    sparks=[(g.rng.uniform(0, 6.283), g.rng.uniform(1.0, 2.5)) for _ in range(4)]))
                g.events.append((g.t, "fin", oi, fin_done)); fin_done += 1
        show_res = res and (g.t - end_t >= FIN0 + FIN_D + 0.1 if fin_n else True)
        # scène
        objs, shadows, segs = [], [], []
        for b in g.balls:
            col = PAL[b["c"]]
            objs.append(("sphere", T(b["x"], b["y"], g.r) @ S(g.r), [v * 0.8 for v in col], [v * 0.08 for v in col], 0.9, 0.3, 80))
            shadows.append((b["x"], b["y"], g.r, g.r))
            for ax, ay in b["anchors"]:
                segs.append(((ax, ay, g.r * 0.6), (b["x"], b["y"], g.r), (*col, 0.55)))
        for sn in g.snaps:
            age = g.t - sn["t"]; a = max(0.0, 1 - age / 0.7)
            cx_, cy_ = sn["C"]; ax, ay = sn["A"]
            if cfg.get("rule") == "steal" and not sn.get("fin"):
                th = g.balls[sn["thief"]]; tc = PAL[th["c"]]
                hot = tuple(min(1.0, v * 0.4 + 0.65) for v in tc)
                if age < 0.35:  # le fil volé s'illumine en rejoignant son nouveau propriétaire
                    segs.append(((ax, ay, g.r * 0.6), (th["x"], th["y"], g.r), (*hot, 0.95 * (1 - age / 0.35))))
            else:
                u = ease(age / 0.45); col = PAL[sn["c"]]; hot = tuple(min(1.0, v * 0.5 + 0.6) for v in col)
                ob = g.balls[sn["owner"]]
                ex, ey = cx_ + (ax - cx_) * u, cy_ + (ay - cy_) * u
                segs.append(((ax, ay, g.r * 0.6), (ex, ey, g.r), (*hot, 0.9 * a)))
                bx_, by_ = ob["x"], ob["y"]
                sx_, sy_ = cx_ + (bx_ - cx_) * u, cy_ + (by_ - cy_) * u
                segs.append(((sx_, sy_, g.r), (bx_, by_, g.r), (*hot, 0.9 * a)))
            for (ang, sp) in sn["sparks"]:
                d_ = sp * age * (1 - age * 0.6)
                objs.append(("sphere_lo", T(cx_ + math.cos(ang) * d_, cy_ + math.sin(ang) * d_, g.r) @ S(0.04 * a + 1e-4),
                             (0, 0, 0), [v * 2.5 * a for v in hot], 0, 0, 10))
        objs.append(("ring", np.eye(4, dtype="f4"), PAL["gold"], [v * 0.05 for v in PAL["gold"]], 1.2, 0.9, 60))
        if segs:
            arr = np.zeros(len(segs), dtype=[("a", "f4", 3), ("b", "f4", 3), ("c", "f4", 4)])
            arr["a"] = [s[0] for s in segs]; arr["b"] = [s[1] for s in segs]; arr["c"] = [s[2] for s in segs]
            lines = line_quads(arr, 0.035)
        else:
            lines = None
        sc = dict(bg_a=cfg["bg_a"], bg_b=cfg["bg_b"], R=R, ring_tint=PAL["gold"], shadows=shadows, objects=objs, lines=lines)
        eye, tgt = cfg["cam"](g.t)
        fr = rr.render(sc, eye, tgt, 30.0, bloom=0.3)
        blend(fr, title, 120, 330)
        # HUD : nombre de fils par couleur + chrono
        hud = Image.new("RGBA", (W, 150), (0, 0, 0, 0)); d = ImageDraw.Draw(hud)
        n = len(g.balls); slot = W / (n + 1)
        for i, b in enumerate(g.balls):
            cx = slot * (i + 0.5) + slot * 0.1
            col = srgb(PAL[b["c"]])
            nm = NAMES[b["c"]]
            d.text((cx - d.textlength(nm, font=F(FONT_SEMI, 26)) / 2, 8), nm, font=F(FONT_SEMI, 26), fill=(*col, 255))
            v = str(len(b["anchors"]))
            lost = g.t - b.get("last_lost", -9) < 0.5
            gain = g.t - b.get("last_gain", -9) < 0.5 and (not lost or b.get("last_gain", -9) > b.get("last_lost", -9))
            if gain:
                lost = False
            vc = srgb(PAL["sage"]) if gain else (srgb(PAL["rose"]) if lost else TXT)
            if gain:
                d.text((cx + d.textlength(str(len(b["anchors"])), font=F(FONT_MONO, 62)) / 2 + 8, 48), f"+{b.get('gain_n', 1)}",
                       font=F(FONT_SEMI, 34), fill=(*srgb(PAL["sage"]), 255))
            d.text((cx - d.textlength(v, font=F(FONT_MONO, 62)) / 2, 40), v, font=F(FONT_MONO, 62), fill=(*vc, 255))
            if lost:
                d.text((cx + d.textlength(v, font=F(FONT_MONO, 62)) / 2 + 8, 48), f"-{b.get('lost_n', 1)}", font=F(FONT_SEMI, 34), fill=(*srgb(PAL["rose"]), 255))
        tl = max(0.0, play - g.t)
        tt = f"{tl:4.1f}s"
        cx = slot * (n + 0.5) + slot * 0.1
        d.text((cx - d.textlength("LEFT", font=F(FONT_SEMI, 26)) / 2, 8), "LEFT", font=F(FONT_SEMI, 26), fill=(*SUBTXT, 255))
        d.text((cx - d.textlength(tt, font=F(FONT_MONO, 62)) / 2, 40), tt, font=F(FONT_MONO, 62), fill=(*TXT, 255))
        a = np.array(hud).astype("f4") / 255
        y0 = cfg["hud_y"]
        f_ = fr[y0:y0 + 150].astype("f4") / 255
        fr[y0:y0 + 150] = (np.clip(f_ * (1 - a[..., 3:4]) + a[..., :3] * a[..., 3:4], 0, 1) * 255).astype(np.uint8)
        if show_res:
            if not hasattr(run_strings, "_rl") or run_strings._rl[0] != res:
                run_strings._rl = (res, text_layer([(res[0], F(FONT_BOLD, 120), res[1], 1500)]))
            blend(fr, run_strings._rl[1], 1440, 1700)
        sink(fr); frames += 1
        if g.done and g.t - end_t > cfg["hold"] + (FIN0 + FIN_D if fin_n else 0):
            break
    dur = frames / FPS
    au = Audio(dur)
    last_snap = -1.0
    for ev in g.events:
        t, kind = ev[0], ev[1]
        if kind == "hit":
            bi, n = ev[2], ev[3]
            f = SCALE[(n + bi * 3) % len(SCALE)] * (1, 0.75, 1.5, 0.5)[bi % 4]
            au.tone(t, f, 0.5, 0.35, 7)
        elif kind == "snap":
            if t - last_snap < 0.06:  # pas plus d'un son de vol toutes les 60 ms
                continue
            last_snap = t
            amp = min(0.45, 0.18 + 0.06 * ev[3])
            au.noise(t, 0.05, amp * 0.6, 80, seed=int(t * 1e3)); au.tone(t, 1318.5 if ev[3] < 3 else 1568.0, 0.15, amp * 0.5, 25)
        elif kind == "fin":
            if t - last_snap < 0.045:
                continue
            last_snap = t
            au.noise(t, 0.04, 0.12, 90, seed=int(t * 1e3) + 7); au.tone(t, 1046.5 + 40 * (ev[3] % 5), 0.12, 0.12, 30)
        elif kind == "end":
            ft = t + (FIN0 + FIN_D + 0.1 if fin_n else 0)
            au.tone(t, 196.0, 0.4, 0.2, 8)  # gong de fin du temps
            for k, f in enumerate([392.0, 493.88, 587.33, 783.99]):
                au.tone(ft + 0.05 * k, f, 1.5, 0.25, 2.5)
    return au, dict(result=res[0] if res else None, strings=[len(b["anchors"]) for b in g.balls])


# ------------------------------------------------------------------ jeu 2 : cups
def ease(x):
    x = min(max(x, 0), 1); return x * x * (3 - 2 * x)


def run_cups(cfg, rr, sink):
    rng = random.Random(cfg["seed"])
    n = cfg["n_cups"]
    rr.add_mesh("cup", round_cup_mesh())
    # emplacements en quinconce
    layouts = {3: [(-2.2, 0), (0, 0), (2.2, 0)],
               4: [(-2.4, 1.0), (0.0, 1.6), (2.4, 1.0), (0, -1.0)],
               5: [(-2.5, 1.2), (0.0, 1.9), (2.5, 1.2), (-1.4, -1.0), (1.4, -1.0)]}
    slots = [(x * 1.12, y * 1.12) for x, y in layouts[n]]
    HALF = 0.78  # écart latéral : les deux gobelets se croisent l'un devant l'autre, sans se toucher
    def swap_xy(i, j, sgn, u):
        ax, ay = slots[i]; bx, by = slots[j]
        mx, my = (ax + bx) / 2, (ay + by) / 2
        hx, hy = ax - mx, ay - my; L_ = math.hypot(hx, hy)
        px, py = -hy / L_ * HALF * sgn, hx / L_ * HALF * sgn
        c, s_ = math.cos(math.pi * u), math.sin(math.pi * u)
        return ((mx + hx * c + px * s_, my + hy * c + py * s_), (mx - hx * c - px * s_, my - hy * c - py * s_))
    pos = [list(s) for s in slots]
    ball_cup = rng.randrange(n)
    # programme : intro (balle visible), descente, mélanges, question, révélation
    swaps = []
    t = 2.6
    dur = cfg["swap_dur0"]
    CLEAR = 1.45  # distance mini entre centres de gobelets (diamètre ~1.3 + marge)
    def path_ok(i, j, sgn):
        for u in np.linspace(0, 1, 40):
            for (px, py) in swap_xy(i, j, sgn, u):
                for k_ in range(n):
                    if k_ not in (i, j) and math.hypot(px - slots[k_][0], py - slots[k_][1]) < CLEAR:
                        return False
        return True
    valid = [(i, j, sg) for i in range(n) for j in range(i + 1, n) for sg in (1, -1) if path_ok(i, j, sg)]
    prev = None
    for k in range(cfg["n_swaps"]):
        choices = [v_ for v_ in valid if (v_[0], v_[1]) != prev] or valid
        i, j, sg = rng.choice(choices)
        prev = (i, j)
        swaps.append((t, dur, i, j, sg))
        t += dur * 1.02
        dur = max(cfg["swap_dur_min"], dur * cfg["swap_accel"])
    t_q = t + 0.3
    t_reveal = t_q + cfg["think"]
    t_end = t_reveal + 2.4
    # suivi des emplacements
    slot_of = list(range(n))
    swap_plan = []
    for (ts, d_, i, j, sg) in swaps:
        ci, cj = slot_of.index(i), slot_of.index(j)  # gobelets aux emplacements i et j
        swap_plan.append((ts, d_, ci, cj, i, j, sg))
        slot_of[ci], slot_of[cj] = j, i
    final_slot = slot_of[ball_cup]
    cup_col = PAL[cfg["cup_color"]]
    title = text_layer([(cfg["title"], F(FONT_BOLD, 80), TXT, 170)])
    sub_layers = {k: text_layer([(v, F(FONT_SEMI, 40), SUBTXT, 268)], shadow=False) for k, v in
                  (("watch", "Watch the gold ball"), ("track", "Keep your eyes on it"), ("q", "Comment your answer"))}
    big = {}
    events = [(0.3, "show")]
    for (ts, d_, *_r) in swap_plan:
        events.append((ts, "swap", d_))
    events += [(t_q, "q"), (t_reveal, "reveal")]
    # projection approximative pour placer les numéros : on calcule via la caméra
    eye, tgt = cfg["cam"](0)
    vp = perspective(30.0, W / H, 1.0, 250.0) @ look_at(eye, tgt)
    def to_px(x, y, z):
        p = vp @ np.array([x, y, z, 1.0], "f4"); p = p[:3] / p[3]
        return (p[0] * 0.5 + 0.5) * W, (1 - (p[1] * 0.5 + 0.5)) * H
    nums = text_layer([(str(k + 1), F(FONT_BOLD, 58), TXT, to_px(*slots[k], -0.15)[1] + 30,
                        to_px(*slots[k], -0.15)[0] - 17) for k in range(n)])
    frames = 0
    tt = 0.0
    while tt <= t_end:
        # positions
        cur = [list(s) for s in slots]
        slot_now = list(range(n))  # gobelet c -> emplacement
        for (ts, d_, ci, cj, i, j, sg) in swap_plan:
            if tt >= ts + d_:
                slot_now[ci], slot_now[cj] = j, i
        cup_pos = [list(slots[slot_now[c]]) for c in range(n)]
        lift = [0.0] * n
        for (ts, d_, ci, cj, i, j, sg) in swap_plan:
            if ts <= tt < ts + d_:
                u = ease((tt - ts) / d_)
                pa, pb = swap_xy(i, j, sg, u)
                cup_pos[ci], cup_pos[cj] = list(pa), list(pb)
        # levée initiale et révélation
        if tt < 1.6:
            lift = [2.0] * n
        elif tt < 2.3:
            lift = [2.0 * (1 - ease((tt - 1.6) / 0.7))] * n
        if tt >= t_reveal:
            lift[ball_cup] = 2.0 * ease(min(1.0, (tt - t_reveal) / 0.5))
            for c in range(n):
                if c != ball_cup:
                    lift[c] = 1.4 * ease(min(1.0, max(0.0, (tt - t_reveal - 0.7) / 0.45)))
        bx, by = cup_pos[ball_cup]
        objs, shadows = [], []
        objs.append(("sphere", T(bx, by, 0.34) @ S(0.34), [v * 0.8 for v in PAL["gold"]], [v * 0.15 for v in PAL["gold"]], 1.5, 0.9, 90))
        shadows.append((bx, by, 0.34, 0.34))
        for c in range(n):
            x, y = cup_pos[c]
            objs.append(("cup", T(x, y, lift[c]), [v * 0.85 for v in cup_col], [v * 0.04 for v in cup_col], 0.8, 0.15, 50))
            shadows.append((x, y, 0.0, 0.75 + lift[c] * 0.25))
        sc = dict(bg_a=cfg["bg_a"], bg_b=cfg["bg_b"], table=1.0, center=(0.0, 0.4), shadows=shadows,
                  sh_off=(0.25, 0.1), objects=objs)
        eye, tgt = cfg["cam"](tt)
        fr = rr.render(sc, eye, tgt, 30.0, bloom=0.25)
        blend(fr, title, 130, 260)
        key = "watch" if tt < 2.3 else ("track" if tt < t_q else "q")
        blend(fr, sub_layers[key], 260, 330)
        if t_q <= tt < t_reveal + 0.4:
            blend(fr, nums)
        if 2.3 <= tt < t_q:
            done_sw = sum(1 for (ts, d_, *_r) in swap_plan if tt >= ts + d_ * 0.5)
            cur_d = cfg["swap_dur0"]
            for (ts, d_, *_r) in swap_plan:
                if tt >= ts: cur_d = d_
            spd = cfg["swap_dur0"] / cur_d
            hudi = Image.new("RGBA", (W, 170), (0, 0, 0, 0)); dh = ImageDraw.Draw(hudi)
            for x, lab, val, vc in ((W * 0.3, "SWAPS", f"{done_sw}/{len(swap_plan)}", TXT),
                                    (W * 0.7, "SPEED", f"x{spd:.1f}", srgb(PAL["gold"]) if spd > 1.95 else TXT)):
                dh.text((x - dh.textlength(lab, font=F(FONT_SEMI, 30)) / 2, 8), lab, font=F(FONT_SEMI, 30), fill=(*SUBTXT, 255))
                dh.text((x - dh.textlength(val, font=F(FONT_MONO, 76)) / 2, 46), val, font=F(FONT_MONO, 76), fill=(*vc, 255))
            a_ = np.array(hudi).astype("f4") / 255; y0 = 1440
            f_ = fr[y0:y0 + 170].astype("f4") / 255
            fr[y0:y0 + 170] = (np.clip(f_ * (1 - a_[..., 3:4]) + a_[..., :3] * a_[..., 3:4], 0, 1) * 255).astype(np.uint8)
        if tt >= t_q:
            if tt < t_reveal:
                txt, col = "WHICH CUP?", srgb(PAL["gold"])
                cd = math.ceil(t_reveal - tt)
                k2 = ("q", cd)
                if k2 not in big:
                    big[k2] = text_layer([(txt, F(FONT_BOLD, 110), col, 1430),
                                          (str(cd), F(FONT_MONO, 90), TXT, 1570)])
            else:
                k2 = ("a",)
                if k2 not in big:
                    big[k2] = text_layer([(f"CUP {final_slot + 1}!", F(FONT_BOLD, 120), srgb(PAL["gold"]), 1450)])
            blend(fr, big[k2], 1380, 1720)
        sink(fr); frames += 1
        tt += 1 / FPS
    dur = frames / FPS
    au = Audio(dur)
    for ev in events:
        t, kind = ev[0], ev[1]
        if kind == "swap":
            au.noise(t, ev[2] * 0.9, 0.25, 6, lp=40, seed=int(t * 1e3))
            au.tone(t + ev[2] * 0.9, 220, 0.15, 0.25, 25)
        elif kind == "q":
            # pas de bips réguliers (règle : jamais de « tic tic » à fréquence constante) -> montée douce
            Lq = cfg["think"]; tt = np.arange(int(Lq * SR)) / SR
            sw = np.sin(2 * np.pi * np.cumsum(300 + 400 * tt / Lq) / SR) * (tt / Lq) ** 2 * 0.12
            st = int(t_q * SR); e = min(len(sw), len(au.buf) - st)
            if e > 0: au.buf[st:st + e] += sw[:e].astype("f4")
        elif kind == "reveal":
            for k, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
                au.tone(t + 0.05 * k, f, 1.4, 0.25, 3)
            au.tone(t + 0.7, 392.0, 0.5, 0.18, 6)
            au.noise(t + 0.7, 0.35, 0.12, 8, lp=40, seed=7)
        elif kind == "show":
            au.tone(t, 659.25, 0.8, 0.3, 4)
    return au, dict(answer=final_slot + 1, swaps=len(swaps))


# ------------------------------------------------------------------ jeu 3 : grow (reprise, palette sobre)
def run_grow(cfg, rr, sink):
    import neon3d as N
    best = None
    for k in range(200):
        c = N.make_cfg(cfg["seed"] * 1000 + k, "tilt", cfg["target"])
        g = N.GrowingBall(c)
        while not g.done and g.t < cfg["target"] + 6:
            g.step(1 / FPS / 8)
        if g.done and (not cfg.get("want") or g.state == cfg["want"]):
            sc_ = abs(g.end_t - (cfg["target"] - 1.6)) - (0.4 if g.state == "escaped" else 0)
            if best is None or sc_ < best[0]:
                best = (sc_, c)
    gc = best[1]
    g = N.GrowingBall(gc)
    R = gc["R"]
    rr.add_mesh("ring_gap", torus_mesh(R, 0.15, gc["gap_half"]))
    title = text_layer([("Will It Escape", F(FONT_BOLD, 74), TXT, 160),
                        ("Before It's Too Big?", F(FONT_BOLD, 74), srgb(PAL["gold"]), 248)])
    col = PAL[cfg["ball_color"]]
    trail = []
    frames = 0
    shake = 0.0; lastb = 0
    rl = None
    srng = random.Random(2)
    while True:
        for _ in range(8):
            g.step(1 / FPS / 8)
        if g.bounces != lastb:
            shake, lastb = 0.12, g.bounces
        shake *= 0.8
        vis = math.hypot(g.x, g.y) < R + 7
        objs = [("ring_gap", RZ(g.gap_angle()), PAL["gold"], [v * 0.05 for v in PAL["gold"]], 1.2, 0.9, 60)]
        if vis:
            objs.append(("sphere", T(g.x, g.y, g.r) @ S(g.r), [v * 0.8 for v in col], [v * 0.08 for v in col], 1.0, 0.3, 80))
        for s in g.sparks:
            objs.append(("sphere_lo", T(s[0], s[1], s[2]) @ S(0.04), (0, 0, 0), [v * 1.5 * s[6] for v in PAL["gold"]], 0, 0, 10))
        trail.append((g.x, g.y, g.r)); trail = trail[-8:]
        sc = dict(bg_a=cfg["bg_a"], bg_b=cfg["bg_b"], R=R, ring_tint=PAL["gold"], objects=objs,
                  shadows=[(g.x, g.y, g.r, g.r)] if vis else [])
        eye, tgt = cfg["cam"](g.t)
        eye = (eye[0] + srng.uniform(-1, 1) * shake, eye[1] + srng.uniform(-1, 1) * shake, eye[2])
        fr = rr.render(sc, eye, tgt, 30.0, bloom=0.3)
        blend(fr, title, 110, 340)
        hud = Image.new("RGBA", (W, 150), (0, 0, 0, 0)); d = ImageDraw.Draw(hud)
        tdisp = min(g.t, g.end_t or g.t)
        for x, lab, val in ((W * 0.27, "BOUNCES", str(g.bounces)), (W * 0.73, "TIME", fmt_time(tdisp))):
            d.text((x - d.textlength(lab, font=F(FONT_SEMI, 26)) / 2, 8), lab, font=F(FONT_SEMI, 26), fill=(*SUBTXT, 255))
            d.text((x - d.textlength(val, font=F(FONT_MONO, 60)) / 2, 40), val, font=F(FONT_MONO, 60), fill=(*TXT, 255))
        a = np.array(hud).astype("f4") / 255
        y0 = cfg["hud_y"]
        f_ = fr[y0:y0 + 150].astype("f4") / 255
        fr[y0:y0 + 150] = (np.clip(f_ * (1 - a[..., 3:4]) + a[..., :3] * a[..., 3:4], 0, 1) * 255).astype(np.uint8)
        if g.done:
            if rl is None:
                txt, c2 = ("ESCAPED!", srgb(PAL["sage"])) if g.state == "escaped" else ("TOO BIG!", srgb(PAL["rose"]))
                rl = text_layer([(txt, F(FONT_BOLD, 120), c2, 1500)])
            blend(fr, rl, 1440, 1700)
        sink(fr); frames += 1
        if g.done and g.t - g.end_t > 1.6:
            break
        if g.t > cfg["target"] + 8:
            break
    dur = frames / FPS
    au = Audio(dur)
    for ev in g.events:
        t = ev[0]
        if ev[1] == "bounce":
            f = 784 * (0.28 / max(ev[3], 0.28)) ** 0.5
            au.tone(t, f, 0.6, 0.35, 6)
        elif ev[1] == "escape":
            for k, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
                au.tone(t + 0.06 * k, f, 1.2, 0.25, 3)
        elif ev[1] == "trapped":
            for f in (196.0, 233.1, 293.7):
                au.tone(t, f, 1.6, 0.3, 2)
    return au, dict(result=g.state, bounces=g.bounces)


# ------------------------------------------------------------------ orchestration
def cam_tilt(tgt_y=1.4, dist=36.0):
    def f(t):
        sway = 0.6 * math.sin(t * 0.35)
        return (5.0 + sway, tgt_y + 11.0, dist), (0, tgt_y - 0.7, 0)
    return f


def cam_table():
    def f(t):
        return (0.6 * math.sin(t * 0.3), -16.5, 22.0), (0, 1.3, 0)
    return f


TITLES = {
    "strings": [("Which Colour Keeps", "Most Strings?", "every bounce adds a string · crossing one cuts it")],
    "cups": [("FIND THE BALL", None, None), ("WHICH CUP?", None, None), ("CAN YOU FOLLOW IT?", None, None)],
}


def make_cfg(game, seed):
    rng = random.Random(seed * 31 + {"strings": 1, "cups": 2, "grow": 3}[game])
    base = dict(game=game, seed=seed, bg_a=(0.008, 0.012, 0.03), bg_b=(0.03, 0.045, 0.09), hud_y=380)
    if game == "strings":
        cols = rng.sample(["gold", "lavender", "sage", "rose"], rng.choice([2, 3]))
        t1, t2, sub = TITLES["strings"][0]
        base.update(title=f"{t1} {t2}" if len(t1 + t2) < 22 else t1 + " " + t2, subtitle=sub, colors=cols,
                    R=4.0, ball_r=0.3, speed=rng.uniform(10.0, 12.0), speed_min=9.5, g=rng.choice([3.0, 5.0, 7.0]), cut_cd=0.9,
                    play_time=rng.choice([18.0, 20.0, 22.0]), hold=2.0, cam=cam_tilt())
        base["title"] = "Who Ends With More Strings?"
        base["subtitle"] = "every bounce adds a string · touch a rival's string to steal it"
        base["rule"] = "steal"
    elif game == "cups":
        t, _, _ = TITLES["cups"][seed % len(TITLES["cups"])]
        base.update(title=t, n_cups=rng.choice([3, 4, 5]), n_swaps=rng.randint(12, 16), swap_dur0=0.75,
                    swap_dur_min=rng.uniform(0.28, 0.36), swap_accel=0.9, think=3.0,
                    cup_color=rng.choice(["steel", "rose", "lavender", "sage"]), cam=cam_table())
    else:
        base.update(target=rng.uniform(9, 13), ball_color=rng.choice(["lavender", "sage", "rose", "pearl"]), cam=cam_tilt())
    return base


def generate(game, seed, out_path, want=None):
    cfg = make_cfg(game, seed)
    if want: cfg["want"] = want
    rr = Renderer()
    tmp = tempfile.mkdtemp()
    vid, wav = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "19", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    sink = lambda fr: p.stdin.write(fr.tobytes())
    au, info = {"strings": run_strings, "cups": run_cups, "grow": run_grow}[game](cfg, rr, sink)
    p.stdin.close(); p.wait()
    au.save(wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-shortest", out_path], check=True)
    info.update(game=game, seed=seed, duration=round(au.dur, 2))
    with open(os.path.splitext(out_path)[0] + ".json", "w") as fh:
        json.dump(info, fh, indent=2)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", choices=["strings", "cups", "grow"], required=True)
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--out")
    ap.add_argument("--batch", type=int, default=0)
    ap.add_argument("--outdir", default="videos")
    ap.add_argument("--want", choices=["escaped", "trapped"])
    a = ap.parse_args()
    s0 = a.seed if a.seed is not None else random.randrange(10**6)
    if a.batch:
        os.makedirs(a.outdir, exist_ok=True)
        for i in range(a.batch):
            out = os.path.join(a.outdir, f"{a.game}_{s0 + i}.mp4")
            print(out, generate(a.game, s0 + i, out), flush=True)
    else:
        print(generate(a.game, s0, a.out or f"{a.game}_{s0}.mp4", a.want))
