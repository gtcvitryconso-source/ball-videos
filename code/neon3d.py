#!/usr/bin/env python3
"""
Moteur de rendu 3D néon (OpenGL headless via moderngl) + jeu "Growing Ball".

Jeu : une bille rebondit dans un anneau qui tourne. Chaque rebond la fait grossir.
Elle doit sortir par l'ouverture avant d'être trop grosse pour passer.

Styles de caméra :
  flat  : vue de face, relief par la lumière, les ombres et le halo (bloom)
  tilt  : vraie 3D, caméra fixe inclinée
  orbit : vraie 3D, caméra qui tourne doucement et réagit aux impacts

Usage : python3 neon3d.py --style tilt --seed 3 --out tilt.mp4 [--seconds 8]
"""
import argparse, math, os, random, subprocess, tempfile, wave, json
import numpy as np
import moderngl
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS, SUB = 1080, 1920, 30, 8
SR = 44100
FONT_BOLD = (lambda p: p if os.path.exists(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "Inter-Bold.otf"))("/usr/share/fonts/opentype/inter/Inter-Bold.otf")
FONT_MONO = (lambda p: p if os.path.exists(p) else os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts", "DejaVuSansMono-Bold.ttf"))("/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf")


# ------------------------------------------------------------------ maths
def perspective(fovy_deg, aspect, near, far):
    f = 1 / math.tan(math.radians(fovy_deg) / 2)
    m = np.zeros((4, 4), "f4")
    m[0, 0] = f / aspect; m[1, 1] = f
    m[2, 2] = (far + near) / (near - far); m[2, 3] = 2 * far * near / (near - far)
    m[3, 2] = -1
    return m


def look_at(eye, target, up=(0, 1, 0)):
    eye, target, up = map(lambda a: np.array(a, "f4"), (eye, target, up))
    f = target - eye; f /= np.linalg.norm(f)
    s = np.cross(f, up); s /= np.linalg.norm(s)
    u = np.cross(s, f)
    m = np.eye(4, dtype="f4")
    m[0, :3], m[1, :3], m[2, :3] = s, u, -f
    m[:3, 3] = -m[:3, :3] @ eye
    return m


def translate(x, y, z):
    m = np.eye(4, dtype="f4"); m[:3, 3] = (x, y, z); return m


def scale(s):
    m = np.eye(4, dtype="f4"); m[0, 0] = m[1, 1] = m[2, 2] = s; return m


def rot_z(a):
    c, s = math.cos(a), math.sin(a)
    m = np.eye(4, dtype="f4"); m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c; return m


def mat_bytes(m):
    return np.ascontiguousarray(m.T).astype("f4").tobytes()


def hsv(h, s=1.0, v=1.0):
    import colorsys
    return colorsys.hsv_to_rgb(h % 1.0, s, v)


# ------------------------------------------------------------------ maillages
def sphere_mesh(nu=40, nv=20):
    verts = []
    for i in range(nv):
        for j in range(nu):
            quad = []
            for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                th = math.pi * (i + di) / nv
                ph = 2 * math.pi * (j + dj) / nu
                p = (math.sin(th) * math.cos(ph), math.sin(th) * math.sin(ph), math.cos(th))
                quad.append(p)
            for a, b, c in ((0, 1, 2), (0, 2, 3)):
                for k in (a, b, c):
                    verts += [*quad[k], *quad[k]]
    return np.array(verts, "f4")


def ring_mesh(r_in, r_out, depth, gap_half, n=240):
    """Anneau extrudé avec une ouverture centrée sur l'angle 0."""
    v = []
    a0, a1 = gap_half, 2 * math.pi - gap_half
    angs = np.linspace(a0, a1, n)
    def P(r, a, z): return (r * math.cos(a), r * math.sin(a), z)
    def tri(p, q, s, nrm):
        for x in (p, q, s):
            v.extend([*x, *nrm])
    for k in range(n - 1):
        a, b = angs[k], angs[k + 1]
        # face avant
        tri(P(r_in, a, depth), P(r_out, a, depth), P(r_out, b, depth), (0, 0, 1))
        tri(P(r_in, a, depth), P(r_out, b, depth), P(r_in, b, depth), (0, 0, 1))
        # paroi intérieure (normale vers le centre)
        m = (a + b) / 2
        ni = (-math.cos(m), -math.sin(m), 0)
        tri(P(r_in, a, 0), P(r_in, b, 0), P(r_in, b, depth), ni)
        tri(P(r_in, a, 0), P(r_in, b, depth), P(r_in, a, depth), ni)
        no = (math.cos(m), math.sin(m), 0)
        tri(P(r_out, a, 0), P(r_out, b, depth), P(r_out, b, 0), no)
        tri(P(r_out, a, 0), P(r_out, a, depth), P(r_out, b, depth), no)
    for a, sgn in ((a0, -1), (a1, 1)):  # bouchons aux extrémités de l'ouverture
        nc = (-math.sin(a) * sgn, math.cos(a) * sgn, 0)
        tri(P(r_in, a, 0), P(r_out, a, 0), P(r_out, a, depth), nc)
        tri(P(r_in, a, 0), P(r_out, a, depth), P(r_in, a, depth), nc)
    return np.array(v, "f4")


# ------------------------------------------------------------------ shaders
VS_LIT = """
#version 330
uniform mat4 mvp; uniform mat4 model;
in vec3 in_pos; in vec3 in_norm;
out vec3 wpos; out vec3 wn;
void main(){ vec4 w = model*vec4(in_pos,1.0); wpos=w.xyz; wn=mat3(model)*in_norm; gl_Position=mvp*vec4(in_pos,1.0);}"""
FS_LIT = """
#version 330
uniform vec3 base; uniform vec3 emis; uniform vec3 front_emis; uniform vec3 cam; uniform float spec_k;
uniform vec3 spill_pos; uniform vec3 spill_col; uniform float r_in; uniform float r_out;
in vec3 wpos; in vec3 wn; out vec4 o;
void main(){
  vec3 n=normalize(wn); vec3 V=normalize(cam-wpos);
  vec3 L1=normalize(vec3(-0.45,0.65,0.75)); vec3 L2=normalize(vec3(0.6,-0.3,0.5));
  float d=max(dot(n,L1),0.0)*0.9+max(dot(n,L2),0.0)*0.25+0.08;
  vec3 Hh=normalize(L1+V); float s=pow(max(dot(n,Hh),0.0),90.0)*spec_k;
  float rim=pow(1.0-max(dot(n,V),0.0),3.0);
  vec3 c=base*d + vec3(s) + emis + rim*base*0.8;
  float rr=length(wpos.xy);
  float strip=max(1.0-smoothstep(0.0,0.07,abs(rr-(r_in+0.06))), 1.0-smoothstep(0.0,0.05,abs(rr-(r_out-0.05))));
  c += front_emis*smoothstep(0.6,0.95,n.z)*strip;
  c += front_emis*0.12*smoothstep(0.6,0.95,n.z);
  float sd=distance(wpos,spill_pos); c += spill_col*base*0.6/(1.0+sd*sd*0.6);
  o=vec4(c,1.0);}"""
FS_PLATE = """
#version 330
uniform vec3 cam; uniform float R; uniform vec3 grid_col; uniform vec3 ball; uniform float ball_r;
uniform vec3 ball_col; uniform vec3 light_off;
in vec3 wpos; in vec3 wn; out vec4 o;
void main(){
  vec2 p=wpos.xy; float r=length(p);
  vec2 g=abs(fract(p*1.0)-0.5); vec2 fw=fwidth(p*1.0);
  float line=1.0-min(smoothstep(0.0,fw.x*1.5,0.5-g.x),smoothstep(0.0,fw.y*1.5,0.5-g.y));
  line = max(1.0 - smoothstep(0.0, 1.6*fw.x, 0.5-g.x), 1.0 - smoothstep(0.0, 1.6*fw.y, 0.5-g.y));
  float fade=exp(-r*r*0.012);
  vec3 c=vec3(0.004,0.004,0.012);
  float inside=1.0-smoothstep(R-0.05,R+0.05,r);
  c += grid_col*line*0.35*fade*(1.0-inside*0.75);
  c += grid_col*0.05*inside*(1.0-r/R);
  // ombre portée de la bille (lumière en haut à gauche)
  vec2 sp=ball.xy+light_off.xy*ball.z; float sdist=length(p-sp);
  c *= mix(0.25,1.0,smoothstep(ball_r*0.5,ball_r*1.6,sdist));
  // lumière colorée de la bille sur le fond
  float bd=length(p-ball.xy); c += ball_col*0.35*exp(-bd*bd/(ball_r*ball_r*6.0+0.3));
  o=vec4(c,1.0);}"""
VS_Q = """
#version 330
in vec2 in_pos; out vec2 uv; void main(){ uv=in_pos*0.5+0.5; gl_Position=vec4(in_pos,0.0,1.0);}"""
FS_BRIGHT = """
#version 330
uniform sampler2D tex; in vec2 uv; out vec4 o;
void main(){ vec3 c=texture(tex,uv).rgb; float l=max(max(c.r,c.g),c.b); o=vec4(c*smoothstep(0.7,1.4,l),1.0);}"""
FS_BLUR = """
#version 330
uniform sampler2D tex; uniform vec2 dir; in vec2 uv; out vec4 o;
void main(){ float w[5]=float[](0.227,0.194,0.121,0.054,0.016); vec3 c=texture(tex,uv).rgb*w[0];
 for(int i=1;i<5;i++){ c+=texture(tex,uv+dir*float(i)).rgb*w[i]; c+=texture(tex,uv-dir*float(i)).rgb*w[i]; }
 o=vec4(c,1.0);}"""
FS_COMP = """
#version 330
uniform sampler2D scene; uniform sampler2D b1; uniform sampler2D b2; uniform float strength; in vec2 uv; out vec4 o;
vec3 aces(vec3 x){ return clamp((x*(2.51*x+0.03))/(x*(2.43*x+0.59)+0.14),0.0,1.0);}
void main(){ vec3 c=texture(scene,uv).rgb + strength*(texture(b1,uv).rgb*0.6+texture(b2,uv).rgb*1.0);
 vec2 q=uv-0.5; c*=1.0-dot(q,q)*0.6;
 o=vec4(pow(aces(c),vec3(1.0/2.2)),1.0);}"""


class Renderer:
    def __init__(self):
        self.ctx = moderngl.create_standalone_context(backend="egl")
        ctx = self.ctx
        self.lit = ctx.program(vertex_shader=VS_LIT, fragment_shader=FS_LIT)
        self.plate = ctx.program(vertex_shader=VS_LIT, fragment_shader=FS_PLATE)
        self.bright = ctx.program(vertex_shader=VS_Q, fragment_shader=FS_BRIGHT)
        self.blur = ctx.program(vertex_shader=VS_Q, fragment_shader=FS_BLUR)
        self.comp = ctx.program(vertex_shader=VS_Q, fragment_shader=FS_COMP)
        q = np.array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1], "f4")
        qb = ctx.buffer(q.tobytes())
        self.q_bright = ctx.vertex_array(self.bright, [(qb, "2f", "in_pos")])
        self.q_blur = ctx.vertex_array(self.blur, [(qb, "2f", "in_pos")])
        self.q_comp = ctx.vertex_array(self.comp, [(qb, "2f", "in_pos")])
        sph = ctx.buffer(sphere_mesh().tobytes())
        self.sphere = ctx.vertex_array(self.lit, [(sph, "3f 3f", "in_pos", "in_norm")])
        sph_lo = ctx.buffer(sphere_mesh(12, 6).tobytes())
        self.sphere_lo = ctx.vertex_array(self.lit, [(sph_lo, "3f 3f", "in_pos", "in_norm")])
        S = 40.0
        pl = np.array([-S, -S, 0, 0, 0, 1, S, -S, 0, 0, 0, 1, S, S, 0, 0, 0, 1,
                       -S, -S, 0, 0, 0, 1, S, S, 0, 0, 0, 1, -S, S, 0, 0, 0, 1], "f4")
        self.plate_vao = ctx.vertex_array(self.plate, [(ctx.buffer(pl.tobytes()), "3f 3f", "in_pos", "in_norm")])
        self.ring_vao = None
        self.r_in = self.r_out = 0.0
        # cibles de rendu
        self.ms_col = ctx.renderbuffer((W, H), 4, samples=4, dtype="f2")
        self.ms_dep = ctx.depth_renderbuffer((W, H), samples=4)
        self.ms_fbo = ctx.framebuffer([self.ms_col], self.ms_dep)
        self.scene_tex = ctx.texture((W, H), 4, dtype="f2")
        self.scene_fbo = ctx.framebuffer([self.scene_tex])
        def mk(w, h):
            t = ctx.texture((w, h), 4, dtype="f2"); t.repeat_x = t.repeat_y = False
            return t, ctx.framebuffer([t])
        self.h1 = [mk(W // 2, H // 2) for _ in range(2)]
        self.h2 = [mk(W // 4, H // 4) for _ in range(2)]
        self.out_tex = ctx.texture((W, H), 3)
        self.out_fbo = ctx.framebuffer([self.out_tex])

    def set_ring(self, r_in, r_out, depth, gap_half):
        self.r_in, self.r_out = r_in, r_out
        buf = self.ctx.buffer(ring_mesh(r_in, r_out, depth, gap_half).tobytes())
        self.ring_vao = self.ctx.vertex_array(self.lit, [(buf, "3f 3f", "in_pos", "in_norm")])

    def draw_lit(self, vao, model, vp, base, emis=(0, 0, 0), front_emis=(0, 0, 0), spec=1.0):
        p = self.lit
        p["r_in"].value, p["r_out"].value = self.r_in, self.r_out
        p["mvp"].write(mat_bytes(vp @ model)); p["model"].write(mat_bytes(model))
        p["base"].value = tuple(base); p["emis"].value = tuple(emis)
        p["front_emis"].value = tuple(front_emis); p["spec_k"].value = spec
        vao.render()

    def render(self, scene, cam_eye, cam_target, fov=30.0, bloom=1.0):
        ctx = self.ctx
        proj = perspective(fov, W / H, 1.0, 200.0)
        view = look_at(cam_eye, cam_target)
        vp = proj @ view
        self.ms_fbo.use(); ctx.viewport = (0, 0, W, H)
        ctx.clear(0.004, 0.004, 0.012, 1.0); ctx.enable(moderngl.DEPTH_TEST)
        b = scene["ball"]
        # fond
        p = self.plate
        p["mvp"].write(mat_bytes(vp)); p["model"].write(mat_bytes(np.eye(4, dtype="f4")))
        p["R"].value = scene["R"]; p["grid_col"].value = scene["grid_col"]
        p["ball"].value = (b["x"], b["y"], b["r"]); p["ball_r"].value = b["r"]
        p["ball_col"].value = b["col"]; p["light_off"].value = (0.35, -0.45, 0.0)
        self.plate_vao.render()
        lp = self.lit
        lp["cam"].value = tuple(cam_eye)
        lp["spill_pos"].value = (b["x"], b["y"], b["r"]); lp["spill_col"].value = b["col"]
        # anneau
        ring_col = scene["ring_col"]
        flash = scene.get("flash", 0.0)
        self.draw_lit(self.ring_vao, rot_z(scene["gap_angle"]), vp, base=[0.10 + c * 0.12 for c in ring_col],
                      emis=[c * (0.02 + 0.5 * flash) for c in ring_col], front_emis=[c * (3.0 + 2.0 * flash) for c in ring_col], spec=0.9)
        # traînée
        lp["spill_col"].value = (0, 0, 0)
        for (tx, ty, tr, a) in scene["trail"]:
            m = translate(tx, ty, tr) @ scale(tr * (0.5 + 0.5 * a))
            self.draw_lit(self.sphere_lo, m, vp, base=(0, 0, 0), emis=[c * 1.2 * a for c in b["col"]], spec=0.0)
        # étincelles
        for (sx, sy, sz, sr, a, col) in scene["sparks"]:
            m = translate(sx, sy, sz) @ scale(sr)
            self.draw_lit(self.sphere_lo, m, vp, base=(0, 0, 0), emis=[c * 3.0 * a for c in col], spec=0.0)
        # bille
        if b["visible"]:
            m = translate(b["x"], b["y"], b["r"]) @ scale(b["r"])
            self.draw_lit(self.sphere, m, vp, base=[c * 0.55 for c in b["col"]], emis=[c * 0.55 for c in b["col"]], spec=1.4)
        ctx.disable(moderngl.DEPTH_TEST)
        ctx.copy_framebuffer(self.scene_fbo, self.ms_fbo)
        # bloom
        (t1a, f1a), (t1b, f1b) = self.h1
        (t2a, f2a), (t2b, f2b) = self.h2
        f1a.use(); ctx.viewport = (0, 0, W // 2, H // 2)
        self.scene_tex.use(0); self.bright["tex"].value = 0; self.q_bright.render()
        for _ in range(2):
            f1b.use(); t1a.use(0); self.blur["tex"].value = 0; self.blur["dir"].value = (2.0 / (W // 2), 0); self.q_blur.render()
            f1a.use(); t1b.use(0); self.blur["dir"].value = (0, 2.0 / (H // 2)); self.q_blur.render()
        f2a.use(); ctx.viewport = (0, 0, W // 4, H // 4)
        t1a.use(0); self.blur["dir"].value = (1.0 / (W // 2), 0); self.q_blur.render()
        for _ in range(3):
            f2b.use(); t2a.use(0); self.blur["dir"].value = (3.0 / (W // 4), 0); self.q_blur.render()
            f2a.use(); t2b.use(0); self.blur["dir"].value = (0, 3.0 / (H // 4)); self.q_blur.render()
        self.out_fbo.use(); ctx.viewport = (0, 0, W, H)
        self.scene_tex.use(0); t1a.use(1); t2a.use(2)
        self.comp["scene"].value, self.comp["b1"].value, self.comp["b2"].value = 0, 1, 2
        self.comp["strength"].value = bloom
        self.q_comp.render()
        data = self.out_fbo.read(components=3)
        return np.frombuffer(data, np.uint8).reshape(H, W, 3)[::-1].copy()


# ------------------------------------------------------------------ jeu
class GrowingBall:
    def __init__(self, cfg):
        self.cfg = cfg
        self.rng = random.Random(cfg["seed"])
        self.R = cfg["R"]
        a = self.rng.uniform(0, 2 * math.pi)
        self.x, self.y = self.rng.uniform(-1, 1), self.rng.uniform(0.5, 1.5)
        sp = cfg["speed"]
        self.vx, self.vy = sp * math.cos(a), sp * abs(math.sin(a)) * 0.6
        self.r = cfg["r0"]
        self.gap = cfg["gap0"]
        self.t = 0.0
        self.bounces = 0
        self.events = []
        self.state = "play"      # play / escaped / trapped
        self.end_t = None
        self.hue = cfg["hue0"]
        self.sparks = []
        self.last_hit = -1

    def gap_angle(self):
        t = self.end_t if (self.state == "trapped" and self.end_t is not None) else self.t
        return self.cfg["gap0"] + self.cfg["omega"] * t

    def fits(self):
        return math.asin(min(self.r / self.R, 1)) < self.cfg["gap_half"] * 0.92

    def step(self, dt):
        c = self.cfg
        if not getattr(self, "wedge", None):
            self.vy -= c["g"] * dt
            self.x += self.vx * dt; self.y += self.vy * dt
        self.t += dt
        d = math.hypot(self.x, self.y)
        if self.state == "play" and d + self.r >= self.R:
            th = math.atan2(self.y, self.x)
            dg = (th - self.gap_angle() + math.pi) % (2 * math.pi) - math.pi
            room = c["gap_half"] - math.asin(min(self.r / self.R, 1))
            if abs(dg) < room:
                self.state, self.end_t = "escaped", self.t
                self.events.append((self.t, "escape"))
                return
            if abs(dg) < c["gap_half"] and not self.fits():
                # arrive pile dans la sortie mais trop grosse : bloquee MAINTENANT
                self.state, self.end_t = "trapped", self.t
                self.events.append((self.t, "trapped"))
                nx, ny = self.x / d, self.y / d
                # coincee dans l'ouverture : elle touche les deux bords du trou
                gh = c["gap_half"]; ga = self.gap_angle()
                Dw = self.R * math.cos(gh) + math.sqrt(max(self.r ** 2 - (self.R * math.sin(gh)) ** 2, 0))
                self.wedge = (Dw, (self.x, self.y), self.t)
                self.vx = self.vy = 0.0
                for _ in range(40):
                    a = th + math.pi + self.rng.uniform(-1.5, 1.5)
                    s = self.rng.uniform(2, 8)
                    self.sparks.append([nx * self.R, ny * self.R, 0.3, s * math.cos(a), s * math.sin(a),
                                        self.rng.uniform(1, 4), 1.0, (1.0, 0.35, 0.4)])
                return
            nx, ny = self.x / d, self.y / d
            vn = self.vx * nx + self.vy * ny
            if vn > 0:
                self.vx -= 2 * vn * nx; self.vy -= 2 * vn * ny
                sp = math.hypot(self.vx, self.vy)
                if sp < c["speed_min"]:
                    self.vx *= c["speed_min"] / sp; self.vy *= c["speed_min"] / sp
                j = self.rng.uniform(-0.08, 0.08)
                cj, sj = math.cos(j), math.sin(j)
                self.vx, self.vy = self.vx * cj - self.vy * sj, self.vx * sj + self.vy * cj
                self.bounces += 1
                self.r = min(self.r + c["dr"], self.R * 0.85)
                self.hue += 0.045
                self.events.append((self.t, "bounce", self.bounces, self.r))
                col = hsv(self.hue)
                for _ in range(26):
                    a = th + math.pi + self.rng.uniform(-1.3, 1.3)
                    s = self.rng.uniform(2, 7)
                    self.sparks.append([nx * self.R, ny * self.R, 0.3, s * math.cos(a), s * math.sin(a),
                                        self.rng.uniform(1, 4), 1.0, col])
            k = (self.R - self.r - 1e-3) / d
            self.x *= k; self.y *= k
        elif self.state == "trapped" and getattr(self, "wedge", None):
            Dw, (x0, y0), t0 = self.wedge
            ga = self.gap_angle()
            u = min(1.0, (self.t - t0) / 0.18); u = 1 - (1 - u) ** 3
            tx, ty = Dw * math.cos(ga), Dw * math.sin(ga)
            self.x, self.y = x0 + (tx - x0) * u, y0 + (ty - y0) * u
            self.vx = self.vy = 0.0
        elif self.state == "trapped" and d + self.r >= self.R:
            nx, ny = self.x / d, self.y / d
            vn = self.vx * nx + self.vy * ny
            if vn > 0:
                self.vx -= 2 * vn * nx; self.vy -= 2 * vn * ny
            k = (self.R - self.r - 1e-3) / d
            self.x *= k; self.y *= k
        for s in self.sparks:
            s[0] += s[3] * dt; s[1] += s[4] * dt; s[2] += s[5] * dt
            s[4] -= 6 * dt; s[6] -= dt * 1.6
        self.sparks = [s for s in self.sparks if s[6] > 0]

    @property
    def done(self):
        return self.state != "play"


# ------------------------------------------------------------------ textes
def font(p, s):
    return ImageFont.truetype(p, s)


def neon_text_layer(lines):
    """lines: (texte, police, couleur, y). Renvoie (rgb float, alpha float) avec halo."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for txt, fnt, col, y in lines:
        x = (W - d.textlength(txt, font=fnt)) / 2
        d.text((x, y), txt, font=fnt, fill=(*col, 255))
    glow = img.filter(ImageFilter.GaussianBlur(14))
    a = np.array(img).astype("f4") / 255
    g = np.array(glow).astype("f4") / 255
    rgb = a[..., :3] * a[..., 3:4] + g[..., :3] * g[..., 3:4] * 1.3
    alpha = np.clip(a[..., 3:4] + g[..., 3:4] * 0.9, 0, 1)
    return rgb, alpha


def blend(frame, rgb, alpha, y0, y1):
    f = frame[y0:y1].astype("f4") / 255
    f = f * (1 - alpha[y0:y1]) + np.clip(rgb[y0:y1], 0, 1)
    frame[y0:y1] = (np.clip(f, 0, 1) * 255).astype(np.uint8)


def hud(frame, game, cfg, accent):
    img = Image.new("RGBA", (W, 140), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    fl, fv = font(FONT_BOLD, 30), font(FONT_MONO, 64)
    t = min(game.t, game.end_t or game.t)
    secs = f"{int(t // 60):02d}:{t % 60:05.2f}"
    d.text((130, 10), "BOUNCES", font=fl, fill=(170, 170, 200, 255))
    d.text((130, 48), f"{game.bounces:>3}", font=fv, fill=(*accent, 255))
    tw = d.textlength("TIME", font=fl)
    d.text((W - 130 - tw, 10), "TIME", font=fl, fill=(170, 170, 200, 255))
    sw = d.textlength(secs, font=fv)
    d.text((W - 130 - sw, 48), secs, font=fv, fill=(240, 240, 255, 255))
    glow = img.filter(ImageFilter.GaussianBlur(8))
    a = np.array(img).astype("f4") / 255; g = np.array(glow).astype("f4") / 255
    rgb = a[..., :3] * a[..., 3:4] + g[..., :3] * g[..., 3:4]
    al = np.clip(a[..., 3:4] + g[..., 3:4] * 0.7, 0, 1)
    y0 = cfg["hud_y"]
    f = frame[y0:y0 + 140].astype("f4") / 255
    frame[y0:y0 + 140] = (np.clip(f * (1 - al) + rgb, 0, 1) * 255).astype(np.uint8)


# ------------------------------------------------------------------ audio
def make_audio(events, duration, path):
    n = int(duration * SR)
    out = np.zeros(n + SR * 2, "f4")
    def tone(t0, f, L, amp, decay, harm=0.25):
        st = int(t0 * SR); tt = np.arange(int(L * SR)) / SR
        w = (np.sin(2 * np.pi * f * tt) + harm * np.sin(6 * np.pi * f * tt)) * np.exp(-tt * decay) * amp
        e = min(len(w), len(out) - st)
        if e > 0: out[st:st + e] += w[:e].astype("f4")
    for ev in events:
        t = ev[0]
        if ev[1] == "bounce":
            r = ev[3]
            f = 880 * (0.25 / max(r, 0.25)) ** 0.5     # plus la bille grossit, plus le son est grave
            tone(t, f, 0.35, 0.5, 9); tone(t, f * 1.5, 0.2, 0.15, 14)
            noise = np.random.default_rng(int(t * 1000)).normal(0, 1, int(0.03 * SR)) * np.exp(-np.arange(int(0.03 * SR)) / SR * 120) * 0.15
            st = int(t * SR); out[st:st + len(noise)] += noise.astype("f4")
        elif ev[1] == "escape":
            for k, f in enumerate([523.25, 659.25, 783.99, 1046.5, 1318.5]):
                tone(t + k * 0.06, f, 0.9, 0.3, 4)
        elif ev[1] == "trapped":
            for f in (130.8, 155.6, 196.0):
                tone(t, f, 1.6, 0.35, 2)
    out = out[:n]
    pk = np.max(np.abs(out)) or 1
    out = np.tanh(out / pk * 1.2) * 0.85
    with wave.open(path, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((out * 32767).astype(np.int16).tobytes())


# ------------------------------------------------------------------ orchestration
def make_cfg(seed, style, seconds):
    rng = random.Random(seed)
    return dict(
        seed=seed, style=style, R=4.0, r0=0.28, dr=rng.uniform(0.10, 0.13),
        speed=rng.uniform(8.5, 10.0), speed_min=8.0, g=9.0,
        gap_half=math.radians(rng.uniform(24, 30)), gap0=rng.uniform(0, 2 * math.pi),
        omega=rng.choice([-1, 1]) * rng.uniform(0.7, 1.1),
        hue0=rng.random(), ring_hue=rng.random(), hold=1.6, target=seconds,
        title="Will It Escape", title2="Before It's Too Big?", hud_y=400,
    )


def pick(cfg):
    """Cherche une variante dont la fin tombe près de la durée visée (rejoue sans rendu)."""
    best = None
    for k in range(200):
        c = dict(cfg, seed=cfg["seed"] * 1000 + k)
        c.update({kk: vv for kk, vv in make_cfg(c["seed"], cfg["style"], cfg["target"]).items()
                  if kk not in ("style", "target", "hud_y")})
        g = GrowingBall(c)
        dt = 1 / FPS / SUB
        while not g.done and g.t < cfg["target"] + 6:
            g.step(dt)
        if g.done:
            score = abs(g.end_t - (cfg["target"] - cfg["hold"]))
            if g.state == "escaped":
                score -= 0.4  # légère préférence pour les fins positives
            if best is None or score < best[0]:
                best = (score, c)
    return best[1]


def camera(style, t, game, shake):
    tgt_y = 1.5
    if style == "flat":
        return (0, tgt_y, 40.5), (0, tgt_y, 0), 30.0
    if style == "tilt":
        return (6.0, tgt_y + 12.0, 36.0), (0, tgt_y - 0.7, 0.0), 30.0
    # orbit : rotation lente + rapprochement progressif + secousse
    yaw = 0.42 * math.sin(t * 0.55)
    pitch = 0.30 + 0.08 * math.sin(t * 0.37)
    dist = 41.0 - 5.0 * min(t / 8.0, 1.0)
    ex = dist * math.sin(yaw) * math.cos(pitch)
    ey = dist * math.sin(pitch) + tgt_y
    ez = dist * math.cos(yaw) * math.cos(pitch)
    sx, sy = shake
    return (ex + sx, ey + sy, ez), (sx * 0.3, tgt_y - 0.4 + sy * 0.3, 0), 30.0


def generate(cfg, out_path):
    cfg = pick(cfg)
    rr = Renderer()
    R = cfg["R"]
    rr.set_ring(R, R + 0.38, 0.9, cfg["gap_half"])
    game = GrowingBall(cfg)
    ring_col = hsv(cfg["ring_hue"], 0.85, 1.0)
    grid_col = hsv(cfg["ring_hue"] + 0.5, 0.7, 1.0)
    accent = tuple(int(255 * c) for c in ring_col)
    title_rgb, title_a = neon_text_layer([
        (cfg["title"], font(FONT_BOLD, 78), (255, 255, 255), 175),
        (cfg["title2"], font(FONT_BOLD, 78), accent, 265)])
    tmp = tempfile.mkdtemp()
    vid, wav = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "19", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    trail = []
    flash = 0.0
    shake_amp = 0.0
    last_b = 0
    res_layer = None
    f = 0
    dt = 1 / FPS / SUB
    rng = random.Random(1)
    while True:
        for _ in range(SUB):
            game.step(dt)
        if game.bounces != last_b:
            flash, shake_amp, last_b = 1.0, 0.25, game.bounces
        flash *= 0.82; shake_amp *= 0.8
        trail.append((game.x, game.y, game.r))
        trail = trail[-10:]
        bcol = hsv(game.hue)
        visible = math.hypot(game.x, game.y) < R + 6
        scene = dict(
            R=R, grid_col=grid_col, ring_col=ring_col, gap_angle=game.gap_angle(), flash=flash,
            ball=dict(x=game.x, y=game.y, r=game.r, col=bcol, visible=visible),
            trail=[(x, y, r, (i + 1) / len(trail) * 0.5) for i, (x, y, r) in enumerate(trail[:-1])] if visible else [],
            sparks=[(s[0], s[1], s[2], 0.05, s[6], s[7]) for s in game.sparks],
        )
        shake = (rng.uniform(-1, 1) * shake_amp, rng.uniform(-1, 1) * shake_amp)
        eye, tgt, fov = camera(cfg["style"], game.t, game, shake)
        frame = rr.render(scene, eye, tgt, fov, bloom=1.1)
        blend(frame, title_rgb, title_a, 120, 400)
        hud(frame, game, cfg, accent)
        if game.done:
            if res_layer is None:
                txt, col = ("ESCAPED!", (90, 255, 150)) if game.state == "escaped" else ("TOO BIG!", (255, 70, 110))
                res_layer = neon_text_layer([(txt, font(FONT_BOLD, 130), col, 1460)])
            blend(frame, res_layer[0], res_layer[1], 1400, 1680)
        p.stdin.write(frame.tobytes())
        f += 1
        if game.done and game.t - game.end_t >= cfg["hold"]:
            break
        if game.t > cfg["target"] + 8:
            break
    p.stdin.close(); p.wait()
    dur = f / FPS
    make_audio(game.events, dur, wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-c:v", "copy",
                    "-c:a", "aac", "-b:a", "160k", "-shortest", out_path], check=True)
    return dict(duration=round(dur, 2), result=game.state, bounces=game.bounces)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--style", choices=["flat", "tilt", "orbit"], default="tilt")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--seconds", type=float, default=9.0)
    ap.add_argument("--out", default="neon.mp4")
    a = ap.parse_args()
    print(generate(make_cfg(a.seed, a.style, a.seconds), a.out))
