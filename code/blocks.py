#!/usr/bin/env python3
"""
Jeu « blocks » : des cubes de 3 couleurs sont éparpillés au sol, puis volent un par un
et s'assemblent en un objet. Le nom de l'objet n'apparaît qu'à la fin.
« What will they become? »

Usage :
  python3 code/blocks.py --seed 3 --out a.mp4 [--model rocket] [--fast]
"""
import argparse, json, math, os, subprocess, tempfile, wave
import numpy as np
import moderngl
from PIL import Image, ImageDraw, ImageFont, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_BOLD = os.path.join(HERE, "fonts", "Inter-Bold.otf")
FONT_SEMI = os.path.join(HERE, "fonts", "Inter-SemiBold.otf")
FPS, SR = 30, 44100

# ------------------------------------------------------------------ palettes (sRGB 0-255)
PALETTES = [
    ("black", "red", "gold", (38, 38, 44), (214, 52, 48), (238, 178, 40)),
    ("white", "blue", "orange", (236, 236, 240), (48, 104, 214), (246, 138, 36)),
    ("green", "yellow", "white", (58, 164, 84), (246, 206, 52), (236, 236, 240)),
    ("purple", "pink", "white", (112, 70, 186), (240, 120, 168), (236, 236, 240)),
    ("navy", "white", "red", (34, 50, 104), (236, 236, 240), (214, 52, 48)),
    ("orange", "black", "white", (246, 138, 36), (38, 38, 44), (236, 236, 240)),
]
GLASS = (130, 200, 240)


# ------------------------------------------------------------------ modèles voxel
class Vox:
    def __init__(self):
        self.v = {}

    def box(self, x0, x1, y0, y1, z0, z1, c):
        for x in range(x0, x1 + 1):
            for y in range(y0, y1 + 1):
                for z in range(z0, z1 + 1):
                    self.v[(x, y, z)] = c

    def put(self, x, y, z, c):
        self.v[(x, y, z)] = c

    def disc_y(self, y, r, c, cx=0, cz=0):  # disque horizontal
        R = int(math.ceil(r))
        for x in range(-R, R + 1):
            for z in range(-R, R + 1):
                if x * x + z * z <= r * r + 0.3:
                    self.v[(cx + x, y, cz + z)] = c

    def disc_z(self, cx, cy, z0, z1, r, c):  # disque vertical (roue), axe z
        R = int(math.ceil(r))
        for x in range(-R, R + 1):
            for y in range(-R, R + 1):
                if x * x + y * y <= r * r + 0.3:
                    for z in range(z0, z1 + 1):
                        self.v[(cx + x, cy + y, z)] = c

    def disc_x(self, x0, x1, cy, cz, r, c):  # disque vertical, axe x
        R = int(math.ceil(r))
        for y in range(-R, R + 1):
            for z in range(-R, R + 1):
                if y * y + z * z <= r * r + 0.3:
                    for x in range(x0, x1 + 1):
                        self.v[(x, cy + y, cz + z)] = c

    def shell(self):
        """Retire les cubes entièrement cachés (6 voisins pleins)."""
        out = {}
        for (x, y, z), c in self.v.items():
            nb = [(x + 1, y, z), (x - 1, y, z), (x, y + 1, z), (x, y - 1, z), (x, y, z + 1), (x, y, z - 1)]
            if not all(n in self.v for n in nb):
                out[(x, y, z)] = c
        return out


def m_rocket():
    V = Vox()
    for y in range(2, 15):
        V.disc_y(y, 2.6, "c" if y in (5, 11) else "a")
    for y, r in ((15, 2.2), (16, 1.8), (17, 1.3), (18, 0.8), (19, 0.0)):
        V.disc_y(y, r, "b")
    V.disc_y(1, 1.6, "c"); V.disc_y(0, 1.0, "c")
    for sx, sz in ((1, 0), (-1, 0), (0, 1), (0, -1)):  # ailerons
        for k in range(3, 6):
            for y in range(0, 7 - (k - 3) * 2):
                V.put(sx * k, y, sz * k, "b")
    for x in (-1, 0, 1):  # hublot
        for y in (8, 9, 10):
            V.put(x, y, 3, "w")
    return V, "ROCKET"


def m_car():
    V = Vox()
    V.box(-8, 8, 2, 4, -3, 3, "b")          # carrosserie
    V.box(-4, 3, 5, 7, -3, 3, "b")          # habitacle
    V.box(-3, 2, 5, 6, -3, -3, "w"); V.box(-3, 2, 5, 6, 3, 3, "w")
    V.box(4, 4, 5, 6, -2, 2, "w")           # pare-brise
    V.box(-5, -5, 5, 6, -2, 2, "w")
    for wx in (-5, 5):
        for wz in ((-4, -3), (3, 4)):
            V.disc_z(wx, 2, wz[0], wz[1], 1.9, "a")
    V.box(9, 9, 2, 2, -3, 3, "a"); V.box(-9, -9, 2, 2, -3, 3, "a")  # pare-chocs
    V.box(9, 9, 3, 3, -3, -2, "c"); V.box(9, 9, 3, 3, 2, 3, "c")     # phares
    V.box(-9, -9, 3, 3, -3, -2, "c"); V.box(-9, -9, 3, 3, 2, 3, "c")
    V.box(-8, 8, 4, 4, -1, 1, "c")          # bande
    return V, "CAR"


def m_house():
    V = Vox()
    V.box(-5, 5, 0, 6, -4, 4, "b")
    for k in range(7):                       # toit à deux pans
        V.box(-6 + k, 6 - k, 7 + k, 7 + k, -5, 5, "a")
    for k in range(6):                       # pignons
        V.box(-5 + k, 5 - k, 7 + k, 7 + k, -4, 4, "b")
    V.box(-1, 1, 0, 3, 5, 5, "c")            # porte
    V.box(-4, -3, 3, 4, 5, 5, "w"); V.box(3, 4, 3, 4, 5, 5, "w")
    V.box(-4, -3, 3, 4, -5, -5, "w"); V.box(3, 4, 3, 4, -5, -5, "w")
    V.box(3, 4, 9, 13, -2, -1, "c")          # cheminée
    V.box(-7, 7, 0, 0, 5, 7, "c")            # terrasse
    return V, "HOUSE"


def m_plane():
    V = Vox()
    V.disc_x(-8, 7, 5, 0, 1.6, "a")          # fuselage
    V.disc_x(8, 9, 5, 0, 1.1, "b"); V.put(10, 5, 0, "b")
    V.box(-1, 2, 5, 5, -10, 10, "c")         # ailes
    V.box(-1, -1, 5, 5, -10, 10, "b")
    V.box(-9, -8, 6, 9, 0, 0, "b")           # dérive
    V.box(-9, -8, 5, 5, -4, 4, "c")          # empennage
    V.box(11, 11, 3, 7, 0, 0, "b")           # hélice
    V.box(11, 11, 5, 5, -2, 2, "b")
    V.box(4, 6, 6, 6, -1, 1, "w")            # cockpit
    for z in (-2, 2):                        # train
        V.box(2, 2, 1, 3, z, z, "a"); V.put(2, 0, z, "a")
    V.box(-7, -7, 1, 3, 0, 0, "a")
    return V, "PLANE"


def m_robot():
    V = Vox()
    V.box(-3, -2, 0, 5, -1, 1, "a"); V.box(2, 3, 0, 5, -1, 1, "a")    # jambes
    V.box(-3, -2, 0, 0, 2, 2, "a"); V.box(2, 3, 0, 0, 2, 2, "a")      # pieds
    V.box(-4, 4, 6, 12, -2, 2, "b")          # corps
    V.box(-2, 2, 8, 10, 3, 3, "c")           # écran poitrine
    V.box(-6, -5, 7, 12, -1, 1, "a"); V.box(5, 6, 7, 12, -1, 1, "a")  # bras
    V.box(-6, -5, 6, 6, -1, 1, "c"); V.box(5, 6, 6, 6, -1, 1, "c")
    V.box(-3, 3, 13, 17, -2, 2, "b")         # tête
    V.box(-2, -1, 15, 15, 3, 3, "w"); V.box(1, 2, 15, 15, 3, 3, "w")  # yeux
    V.box(-1, 1, 14, 14, 3, 3, "a")
    V.box(0, 0, 18, 19, 0, 0, "a"); V.put(0, 20, 0, "c")             # antenne
    return V, "ROBOT"


def m_boat():
    V = Vox()
    for y in range(0, 5):                    # coque effilée à l'avant
        hx = 6 + y; hz = 2 + min(y, 2)
        for x in range(-hx, hx + 4):
            zz = hz if x <= hx - 2 else max(0, hz - (x - hx + 2))
            for z in range(-zz, zz + 1):
                V.put(x, y, z, "c" if (y == 3 and abs(z) == zz) else "a")
    V.box(-5, 3, 5, 7, -2, 2, "b")           # cabine
    V.box(-4, 2, 6, 6, 3, 3, "w"); V.box(-4, 2, 6, 6, -3, -3, "w"); V.box(4, 4, 6, 6, -1, 1, "w")
    V.box(-3, -2, 8, 10, -1, 0, "c")         # cheminée
    V.box(-3, -2, 11, 11, -1, 0, "a")
    V.box(6, 6, 5, 9, 0, 0, "b"); V.box(-9, -9, 5, 7, 0, 0, "b")  # mâts
    return V, "BOAT"


MODELS = {"rocket": m_rocket, "car": m_car, "house": m_house,
          "plane": m_plane, "robot": m_robot, "boat": m_boat}


# ------------------------------------------------------------------ maths
def perspective(fovy, aspect, near, far):
    f = 1 / math.tan(math.radians(fovy) / 2)
    m = np.zeros((4, 4), "f4")
    m[0, 0] = f / aspect; m[1, 1] = f
    m[2, 2] = (far + near) / (near - far); m[2, 3] = 2 * far * near / (near - far); m[3, 2] = -1
    return m


def ortho(s, near, far):
    m = np.eye(4, dtype="f4")
    m[0, 0] = m[1, 1] = 1 / s; m[2, 2] = -2 / (far - near); m[2, 3] = -(far + near) / (far - near)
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


def mb(m):
    return np.ascontiguousarray(m.T).astype("f4").tobytes()


def rot_matrices(yaw, pitch, roll):
    """Matrices de rotation (N,3,3) à partir d'angles (N,)."""
    cy, sy = np.cos(yaw), np.sin(yaw)
    cp, sp = np.cos(pitch), np.sin(pitch)
    cr, sr = np.cos(roll), np.sin(roll)
    N = len(yaw)
    Ry = np.zeros((N, 3, 3), "f4"); Ry[:, 0, 0] = cy; Ry[:, 0, 2] = sy; Ry[:, 1, 1] = 1; Ry[:, 2, 0] = -sy; Ry[:, 2, 2] = cy
    Rx = np.zeros((N, 3, 3), "f4"); Rx[:, 0, 0] = 1; Rx[:, 1, 1] = cp; Rx[:, 1, 2] = -sp; Rx[:, 2, 1] = sp; Rx[:, 2, 2] = cp
    Rz = np.zeros((N, 3, 3), "f4"); Rz[:, 0, 0] = cr; Rz[:, 0, 1] = -sr; Rz[:, 1, 0] = sr; Rz[:, 1, 1] = cr; Rz[:, 2, 2] = 1
    return Ry @ Rx @ Rz


def cube_mesh():
    v = []
    for ax in range(3):
        for sgn in (1, -1):
            n = [0, 0, 0]; n[ax] = sgn
            u = [0, 0, 0]; u[(ax + 1) % 3] = 1
            w = [0, 0, 0]; w[(ax + 2) % 3] = 1
            c = np.array(n, "f4") * 0.5
            u = np.array(u, "f4") * 0.5; w = np.array(w, "f4") * 0.5
            q = [c - u - w, c + u - w, c + u + w, c - u + w]
            tri = [q[0], q[1], q[2], q[0], q[2], q[3]] if sgn > 0 else [q[0], q[2], q[1], q[0], q[3], q[2]]
            for p in tri:
                v += [*p, *n]
    return np.array(v, "f4")


# ------------------------------------------------------------------ shaders
VS_CUBE = """
#version 330
uniform mat4 vp; uniform mat4 lvp;
in vec3 in_pos; in vec3 in_norm; in vec4 m0; in vec4 m1; in vec4 m2; in vec4 m3; in vec3 in_col;
out vec3 wpos; out vec3 wn; out vec3 col; out vec3 lpos; out vec3 lcl; out vec3 nl;
void main(){ mat4 M=mat4(m0,m1,m2,m3); vec4 w=M*vec4(in_pos,1.0);
 wpos=w.xyz; wn=mat3(M)*in_norm; col=in_col; lcl=in_pos; nl=in_norm;
 vec4 l=lvp*w; lpos=l.xyz*0.5+0.5; gl_Position=vp*w; }"""
VS_DEPTH = """
#version 330
uniform mat4 lvp; in vec3 in_pos; in vec4 m0; in vec4 m1; in vec4 m2; in vec4 m3;
void main(){ gl_Position=lvp*mat4(m0,m1,m2,m3)*vec4(in_pos,1.0); }"""
FS_DEPTH = """
#version 330
out vec4 o; void main(){ o=vec4(1.0); }"""
COMMON = """
uniform sampler2DShadow smap; uniform vec3 ldir; uniform vec3 cam; uniform vec3 sky; uniform float texel;
float shadow(vec3 lp, float bias){
  if(lp.x<0.0||lp.x>1.0||lp.y<0.0||lp.y>1.0) return 1.0;
  float s=0.0; for(int i=-1;i<=1;i++) for(int j=-1;j<=1;j++)
    s+=texture(smap, vec3(lp.xy+vec2(i,j)*texel, lp.z-bias));
  return s/9.0; }
vec3 fog(vec3 c, vec3 p){ float d=length(p.xz-cam.xz); return mix(c, sky, smoothstep(70.0,170.0,d)); }
"""
FS_CUBE = """
#version 330
""" + COMMON + """
in vec3 wpos; in vec3 wn; in vec3 col; in vec3 lpos; in vec3 lcl; in vec3 nl; out vec4 o;
void main(){
  vec3 n=normalize(wn); vec3 V=normalize(cam-wpos);
  float df=max(dot(n,ldir),0.0); float sh=shadow(lpos,0.0015);
  vec3 a=abs(lcl)*2.0*(1.0-abs(nl)); float ed=max(a.x,max(a.y,a.z));
  float bev=1.0-0.28*smoothstep(0.80,0.97,ed);
  float amb=0.42+0.18*n.y;
  vec3 h=normalize(ldir+V); float sp=pow(max(dot(n,h),0.0),40.0)*0.18*sh;
  vec3 c=col*(amb+0.78*df*sh)*bev+sp;
  o=vec4(pow(fog(c,wpos),vec3(1.0/2.2)),1.0); }"""
VS_FLOOR = """
#version 330
uniform mat4 vp; uniform mat4 lvp; in vec3 in_pos; out vec3 wpos; out vec3 lpos;
void main(){ wpos=in_pos; vec4 l=lvp*vec4(in_pos,1.0); lpos=l.xyz*0.5+0.5; gl_Position=vp*vec4(in_pos,1.0);} """
FS_FLOOR = """
#version 330
""" + COMMON + """
uniform vec3 fa; uniform vec3 fb;
in vec3 wpos; in vec3 lpos; out vec4 o;
void main(){
  vec2 g=floor(wpos.xz/2.0); float k=mod(g.x+g.y,2.0);
  vec3 c=mix(fa,fb,k); float sh=shadow(lpos,0.002);
  c*=0.55+0.45*sh;
  o=vec4(pow(fog(c,wpos),vec3(1.0/2.2)),1.0); }"""


def lin(c):
    return tuple((v / 255.0) ** 2.2 for v in c)


class Renderer:
    def __init__(self, W, H, SM=2048):
        self.W, self.H = W, H
        ctx = self.ctx = moderngl.create_standalone_context(backend="egl")
        self.p_cube = ctx.program(vertex_shader=VS_CUBE, fragment_shader=FS_CUBE)
        self.p_depth = ctx.program(vertex_shader=VS_DEPTH, fragment_shader=FS_DEPTH)
        self.p_floor = ctx.program(vertex_shader=VS_FLOOR, fragment_shader=FS_FLOOR)
        self.cube = ctx.buffer(cube_mesh().tobytes())
        self.inst = ctx.buffer(reserve=4 * 19 * 4000, dynamic=True)
        self.vao_cube = ctx.vertex_array(self.p_cube, [
            (self.cube, "3f 3f", "in_pos", "in_norm"),
            (self.inst, "4f 4f 4f 4f 3f/i", "m0", "m1", "m2", "m3", "in_col")])
        self.vao_depth = ctx.vertex_array(self.p_depth, [
            (self.cube, "3f 12x", "in_pos"),
            (self.inst, "4f 4f 4f 4f 12x/i", "m0", "m1", "m2", "m3")])
        S = 200.0
        fl = np.array([-S, 0, -S, S, 0, S, S, 0, -S, -S, 0, -S, -S, 0, S, S, 0, S], "f4")
        self.vao_floor = ctx.vertex_array(self.p_floor, [(ctx.buffer(fl.tobytes()), "3f", "in_pos")])
        self.smap = ctx.depth_texture((SM, SM))
        self.smap.compare_func = "<="
        self.smap.filter = (moderngl.LINEAR, moderngl.LINEAR)
        self.sfbo = ctx.framebuffer(depth_attachment=self.smap)
        self.SM = SM
        self.ms = ctx.framebuffer([ctx.renderbuffer((W, H), 3, samples=4)], ctx.depth_renderbuffer((W, H), samples=4))
        self.out = ctx.framebuffer([ctx.renderbuffer((W, H), 3)])

    def render(self, inst, eye, target, fov, ldir, lvp, sky, fa, fb):
        ctx = self.ctx
        n = len(inst)
        self.inst.write(inst.astype("f4").tobytes())
        # ombre
        self.sfbo.use(); ctx.viewport = (0, 0, self.SM, self.SM); self.sfbo.clear(depth=1.0)
        ctx.enable(moderngl.DEPTH_TEST)
        self.p_depth["lvp"].write(mb(lvp))
        self.vao_depth.render(instances=n)
        # scène
        vp = perspective(fov, self.W / self.H, 0.5, 300.0) @ look_at(eye, target)
        self.ms.use(); ctx.viewport = (0, 0, self.W, self.H)
        sk = tuple(c ** (1 / 2.2) for c in sky)
        self.ms.clear(*sk, 1.0, depth=1.0)
        self.smap.use(0)
        for p in (self.p_cube, self.p_floor):
            for name, val in (("smap", 0), ("ldir", tuple(ldir)), ("cam", tuple(eye)),
                              ("sky", sky), ("texel", 1.0 / self.SM)):
                if name in p:
                    p[name].value = val
            p["vp"].write(mb(vp)); p["lvp"].write(mb(lvp))
        self.p_floor["fa"].value = fa; self.p_floor["fb"].value = fb
        self.vao_floor.render()
        self.vao_cube.render(instances=n)
        ctx.copy_framebuffer(self.out, self.ms)
        return np.frombuffer(self.out.read(components=3), np.uint8).reshape(self.H, self.W, 3)[::-1].copy()


# ------------------------------------------------------------------ texte
_fonts = {}
def F(path, size):
    k = (path, size)
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(path, size)
    return _fonts[k]


def text_img(txt, font, fill=(255, 255, 255), stroke=0, stroke_fill=(0, 0, 0), shadow=12):
    d = ImageDraw.Draw(Image.new("RGBA", (10, 10)))
    x0, y0, x1, y1 = d.textbbox((0, 0), txt, font=font, stroke_width=stroke)
    pad = shadow * 3 + 10
    im = Image.new("RGBA", (x1 - x0 + 2 * pad, y1 - y0 + 2 * pad), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((pad - x0, pad - y0), txt, font=font, fill=(*fill, 255),
                            stroke_width=stroke, stroke_fill=(*stroke_fill, 255))
    if shadow:
        a = im.split()[3].filter(ImageFilter.GaussianBlur(shadow))
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0)); sh.putalpha(a.point(lambda v: int(v * 0.55)))
        base = Image.new("RGBA", im.size, (0, 0, 0, 0))
        base.alpha_composite(sh, (0, shadow // 2)); base.alpha_composite(im)
        im = base
    return im


def paste(frame, im, cx, cy, scale=1.0, alpha=1.0):
    if scale <= 0.01 or alpha <= 0.01:
        return
    if abs(scale - 1) > 1e-3:
        im = im.resize((max(1, int(im.width * scale)), max(1, int(im.height * scale))), Image.BICUBIC)
    H, W = frame.shape[:2]
    x0, y0 = int(cx - im.width / 2), int(cy - im.height / 2)
    a = np.array(im).astype("f4") / 255
    sx0, sy0 = max(0, -x0), max(0, -y0)
    ex, ey = min(im.width, W - x0), min(im.height, H - y0)
    if ex <= sx0 or ey <= sy0:
        return
    sub = a[sy0:ey, sx0:ex]
    al = sub[..., 3:4] * alpha
    reg = frame[y0 + sy0:y0 + ey, x0 + sx0:x0 + ex].astype("f4") / 255
    frame[y0 + sy0:y0 + ey, x0 + sx0:x0 + ex] = (np.clip(reg * (1 - al) + sub[..., :3] * al, 0, 1) * 255).astype(np.uint8)


# ------------------------------------------------------------------ audio
class Audio:
    def __init__(self, dur):
        self.buf = np.zeros(int((dur + 3) * SR), "f4"); self.dur = dur

    def add(self, t, w):
        st = int(t * SR); e = min(len(w), len(self.buf) - st)
        if e > 0 and st >= 0:
            self.buf[st:st + e] += w[:e]

    def tone(self, t, f, L, amp, decay, harm=0.25, attack=0.003):
        tt = np.arange(int(L * SR)) / SR
        env = np.exp(-tt * decay) * np.minimum(1, tt / attack)
        w = (np.sin(2 * np.pi * f * tt) + harm * np.sin(4 * np.pi * f * tt) + 0.1 * np.sin(6 * np.pi * f * tt)) * env * amp
        self.add(t, w.astype("f4"))

    def noise(self, t, L, amp, decay, lp=1, seed=0, attack=0.001):
        n = int(L * SR); tt = np.arange(n) / SR
        x = np.random.default_rng(seed).normal(0, 1, n)
        if lp > 1:
            x = np.convolve(x, np.ones(lp) / lp, "same")
        x *= np.exp(-tt * decay) * np.minimum(1, tt / attack) * amp
        self.add(t, x.astype("f4"))

    def save(self, path):
        out = self.buf[:int(self.dur * SR)]
        pk = np.max(np.abs(out)) or 1
        out = np.tanh(out / pk * 1.2) * 0.85
        fade = int(0.4 * SR); out[-fade:] *= np.linspace(1, 0, fade)
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((out * 32767).astype(np.int16).tobytes())


PENTA = [0, 2, 4, 7, 9]
def note(base, k):
    return base * 2 ** ((12 * (k // 5) + PENTA[k % 5]) / 12)


# ------------------------------------------------------------------ simulation / rendu
def ease_io(x):
    x = np.clip(x, 0, 1); return x * x * (3 - 2 * x)


def generate(seed, out_path, model=None, fast=False):
    rng = np.random.default_rng(seed)
    names = sorted(MODELS)
    model = model or names[seed % len(names)]
    V, label = MODELS[model]()
    vox = V.shell()
    pal = PALETTES[(seed // len(names) + seed) % len(PALETTES)]
    cmap = {"a": lin(pal[3]), "b": lin(pal[4]), "c": lin(pal[5]), "w": lin(GLASS)}

    keys = list(vox)
    P = np.array(keys, "f4")
    P[:, 0] -= (P[:, 0].min() + P[:, 0].max()) / 2
    P[:, 2] -= (P[:, 2].min() + P[:, 2].max()) / 2
    P[:, 1] += 0.5
    COL = np.array([cmap[vox[k]] for k in keys], "f4")
    N = len(P)
    top = float(P[:, 1].max()); span = float(max(np.ptp(P[:, 0]), np.ptp(P[:, 2]), top))

    # ordre de construction : de bas en haut, en tournant autour du centre
    ang = np.arctan2(P[:, 2], P[:, 0])
    order = np.lexsort((ang + rng.uniform(0, 0.6, N), P[:, 1]))
    P, COL = P[order], COL[order]

    # positions de départ : éparpillées au sol (anneau), certaines empilées
    r0 = rng.uniform(span * 0.75 + 4, span * 0.75 + 16, N)
    a0 = rng.uniform(0, 2 * np.pi, N)
    S0 = np.stack([r0 * np.cos(a0), np.full(N, 0.5), r0 * np.sin(a0)], 1).astype("f4")
    stack = rng.random(N) < 0.18
    S0[stack, 1] += 1.0
    yaw0 = rng.uniform(0, 2 * np.pi, N)
    tilt0 = np.where(rng.random(N) < 0.25, rng.uniform(-0.5, 0.5, N), 0.0)

    # chute initiale (intro) : les cubes tombent du ciel
    T_DROP = rng.uniform(0.0, 0.8, N)
    H_DROP = rng.uniform(14, 30, N)

    T0, TB = 1.4, 10.0
    u = np.linspace(0, 1, N)
    T_LAUNCH = T0 + TB * u ** 0.62 + rng.uniform(0, 0.04, N)
    FLY = np.interp(u, [0, 1], [0.85, 0.5])
    T_LAND = T_LAUNCH + FLY
    t_done = float(T_LAND.max())
    T_REVEAL = t_done + 0.45
    DUR = T_REVEAL + 3.2
    spinx = rng.choice([-1, 1], N) * rng.integers(1, 3, N) * 2 * np.pi
    spinz = rng.choice([-1, 0, 1], N) * 2 * np.pi

    W, H = (540, 960) if fast else (1080, 1920)
    R = Renderer(W, H, 1024 if fast else 2048)
    k = W / 1080

    sky = lin((176, 190, 208))
    fa, fb = lin((124, 138, 160)), lin((112, 126, 148))
    ldir = np.array([-0.45, 1.0, 0.55], "f4"); ldir /= np.linalg.norm(ldir)
    ls = span * 0.75 + 22
    lvp = ortho(ls, 1.0, 160.0) @ look_at(ldir * 70, (0, 0, 0))

    # textes
    t_title = text_img("WHAT WILL IT BECOME?", F(FONT_BOLD, int(76 * k)), stroke=int(5 * k), shadow=int(10 * k))
    t_sub = text_img("Guess before the end", F(FONT_SEMI, int(54 * k)), fill=(255, 245, 225), stroke=int(4 * k), shadow=int(8 * k))
    big = F(FONT_BOLD, int(min(230, 1500 / max(4, len(label))) * k))
    t_label = text_img(label, big, stroke=int(10 * k), shadow=int(16 * k))

    # audio
    A = Audio(DUR)
    beat = 60 / 112
    nb = int(DUR / beat) + 1
    bass = [110.0, 110.0, 87.31, 98.0]
    for i in range(nb):
        t = i * beat
        if t > T_REVEAL - 0.15 and t < T_REVEAL + 0.1:
            continue
        A.tone(t, 55, 0.35, 0.55, 14, harm=0.1)                     # kick
        A.noise(t + beat / 2, 0.06, 0.10, 60, seed=i)                 # charleston
        if i % 2 == 0:
            A.tone(t, bass[(i // 4) % 4], beat * 1.8, 0.16, 2.2, harm=0.4, attack=0.02)
    for i in range(N):
        kk = int(u[i] * 12)
        A.tone(float(T_LAND[i]), note(392, kk), 0.12, 0.10, 45, harm=0.5)
        A.noise(float(T_LAND[i]), 0.03, 0.06, 120, lp=3, seed=1000 + i)
    for i in range(0, N, 3):
        A.noise(float(T_DROP[i]) + 0.55, 0.03, 0.05, 120, lp=3, seed=5000 + i)
    for j, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
        A.tone(T_REVEAL + j * 0.07, f, 1.8, 0.22, 2.0, harm=0.3)
    A.noise(T_REVEAL - 0.35, 0.5, 0.12, 4, lp=6, seed=9, attack=0.3)

    tmp = tempfile.mkdtemp()
    wav = os.path.join(tmp, "a.wav"); A.save(wav)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast" if fast else "medium",
                           "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
                           "-movflags", "+faststart", out_path], stdin=subprocess.PIPE)
    nf = int(DUR * FPS)
    th0 = float(rng.choice([1.0, -1.0])) - 0.13 * DUR   # finit en vue de trois-quarts avant
    for fi in range(nf):
        t = fi / FPS
        # état des cubes
        s = np.clip((t - T_LAUNCH) / FLY, 0, 1)
        e = ease_io(s)
        # au sol (avec chute d'intro)
        fall = np.clip((t - T_DROP) / 0.55, 0, 1)
        ground = S0.copy()
        ground[:, 1] += (1 - fall ** 2) * H_DROP
        pos = ground * (1 - e[:, None]) + P * e[:, None]
        dist = np.linalg.norm(P - S0, axis=1)
        pos[:, 1] += np.sin(np.pi * s) * (3 + dist * 0.22)
        # petit rebond à l'atterrissage
        land = np.clip((t - T_LAND) / 0.25, 0, 1)
        bump = np.where((t > T_LAND) & (land < 1), np.sin(np.pi * land) * 0.18 * (1 - land), 0)
        pos[:, 1] += bump
        # saut final
        if t > T_REVEAL:
            h = (t - T_REVEAL) / 0.5
            if h < 1:
                pos[:, 1] += np.sin(np.pi * h) * 1.6 * (e >= 1)
        yaw = yaw0 * (1 - e)
        pitch = spinx * (1 - e) * (s > 0) + tilt0 * (1 - e)
        roll = spinz * (1 - e) * (s > 0)
        Rm = rot_matrices(yaw, pitch, roll)
        sc = np.where(e >= 1, 0.985, 0.95)
        M = np.zeros((N, 4, 4), "f4")
        M[:, :3, :3] = Rm * sc[:, None, None]
        M[:, :3, 3] = pos; M[:, 3, 3] = 1
        inst = np.concatenate([M.transpose(0, 2, 1).reshape(N, 16), COL], 1)  # colonnes

        # caméra : orbite lente, se rapproche pendant la construction
        prog = float(np.clip((t - T0) / (t_done - T0), 0, 1))
        th = th0 + 0.13 * t
        d_end = max(span, top) * 2.5 + 12
        dist_c = d_end * (1.25 - 0.25 * ease_io(prog))
        ty = top * (0.35 + 0.3 * prog)
        eye = (dist_c * math.cos(th), ty + dist_c * 0.32, dist_c * math.sin(th))
        target = (0, ty, 0)
        frame = R.render(inst, eye, target, 36, ldir, lvp, sky, fa, fb)

        # textes
        if t < T_REVEAL:
            a_in = min(1, t / 0.4)
            paste(frame, t_title, W / 2, 210 * k, 1.0, a_in)
            paste(frame, t_sub, W / 2, 305 * k, 1.0, a_in)
            done = int((T_LAND <= t).sum())
            cnt = text_img(f"{done} / {N}", F(FONT_BOLD, int(50 * k)), stroke=int(4 * k), shadow=int(6 * k))
            paste(frame, cnt, W / 2, 390 * k, 1.0, a_in * 0.9)
        else:
            x = (t - T_REVEAL) / 0.35
            scl = 1.0 + 0.25 * math.sin(min(1, x) * math.pi) if x < 1 else 1.0
            scl *= min(1, 0.4 + x)
            paste(frame, t_label, W / 2, 300 * k, scl, min(1, x * 2))
        ff.stdin.write(frame.tobytes())
    ff.stdin.close(); ff.wait()
    info = dict(game="blocks", result=label.lower(), model=model, colors=list(pal[:3]),
                blocks=N, duration=round(DUR, 2))
    json.dump(info, open(os.path.splitext(out_path)[0] + ".json", "w"))
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="blocks.mp4")
    ap.add_argument("--model", default=None)
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args()
    print(json.dumps(generate(a.seed, a.out, a.model, a.fast)))
