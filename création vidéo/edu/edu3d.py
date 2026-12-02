"""Vidéos éducatives 3D low-poly (style boatmap) : voix edge-tts + scènes + sous-titres mot à mot.
Usage : python3 edu3d.py --voice voix.mp3 --words voix.words.json --out fusee.mp4
"""
import argparse, json, math, os, subprocess, tempfile, wave
import numpy as np
import moderngl
from PIL import Image, ImageDraw
import studio3d as S3
from studio3d import (W, H, FPS, SR, perspective, look_at, T, mb, lathe, sphere_mesh, F,
                      FONT_BOLD, FONT_SEMI, Audio)

# ------------------------------------------------------------------ maths
def Sx(x, y, z):
    m = np.eye(4, dtype="f4"); m[0, 0], m[1, 1], m[2, 2] = x, y, z; return m
def RX(a):
    c, s = math.cos(a), math.sin(a); m = np.eye(4, dtype="f4")
    m[1, 1], m[1, 2], m[2, 1], m[2, 2] = c, -s, s, c; return m
def RY(a):
    c, s = math.cos(a), math.sin(a); m = np.eye(4, dtype="f4")
    m[0, 0], m[0, 2], m[2, 0], m[2, 2] = c, s, -s, c; return m
def RZ(a):
    c, s = math.cos(a), math.sin(a); m = np.eye(4, dtype="f4")
    m[0, 0], m[0, 1], m[1, 0], m[1, 1] = c, -s, s, c; return m
def ease(x):
    x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)
def lerp(a, b, u):
    return tuple(np.array(a, "f4") * (1 - u) + np.array(b, "f4") * u)
def clamp01(x):
    return min(1.0, max(0.0, x))

# ------------------------------------------------------------------ maillages
def cyl(r, z0, z1, rb=0.015, n=40):
    return lathe([(0, z0), (r - rb, z0), (r, z0 + rb), (r, z1 - rb), (r - rb, z1), (0, z1)], n)
def box_mesh():
    v = []
    for ax in range(3):
        for sg in (-1, 1):
            n = [0, 0, 0]; n[ax] = sg
            u, w = [a for a in range(3) if a != ax]
            pts = []
            for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                p = [0, 0, 0]; p[ax] = sg * 0.5; p[u] = a * 0.5; p[w] = b * 0.5; pts.append(p)
            for tri in ((0, 1, 2), (0, 2, 3)):
                for k in tri: v += [*pts[k], *n]
    return np.array(v, "f4")
def bell_mesh():
    return lathe([(0.0, 0.0), (0.028, 0.0), (0.034, -0.04), (0.06, -0.17), (0.058, -0.18), (0.0, -0.17)], 24)
def fairing_mesh():
    pr = [(0, 0)]
    for k in range(13):
        u = k / 12; pr.append((0.2 * math.sqrt(max(0.0, 1 - u ** 1.6)) if k < 12 else 0.0, 1.25 * u))
    return lathe(pr, 40)
def flame_mesh():
    pr = [(0.0, 0.0)] + [(0.055 * (1 - u) ** 0.7 + 0.002, -u) for u in np.linspace(0, 1, 14)] + [(0.0, -1.0)]
    return lathe(pr, 24)

BG_VS = S3.VS_Q
BG_FS = """#version 330
uniform vec3 top; uniform vec3 mid; uniform vec3 bot; uniform float hz; in vec2 uv; out vec4 o;
void main(){ float y=uv.y; vec3 c = y>hz ? mix(mid, top, smoothstep(hz, 1.0, y)) : mix(bot, mid, smoothstep(0.0, hz, y));
 o=vec4(c,1.0);}"""


class EduRenderer(S3.Renderer):
    def __init__(self):
        super().__init__()
        ctx = self.ctx
        self.bg = ctx.program(vertex_shader=BG_VS, fragment_shader=BG_FS)
        qb = ctx.buffer(np.array([-1, -1, 1, -1, -1, 1, -1, 1, 1, -1, 1, 1], "f4").tobytes())
        self.bg_vao = ctx.vertex_array(self.bg, [(qb, "2f", "in_pos")])
        for name, data in (("stage", cyl(0.18, 0.0, 4.2)), ("band", cyl(0.183, 3.62, 4.2, 0.008)),
                           ("s2", cyl(0.18, 0.0, 1.5)), ("fairing", fairing_mesh()), ("bell", bell_mesh()),
                           ("box", box_mesh()), ("flame", flame_mesh()), ("ball", sphere_mesh(24, 12))):
            self.add_mesh(name, data)

    def render(self, sc, eye, target, fov=34.0, bloom=0.45, up=(0, 0, 1)):
        ctx = self.ctx
        view = look_at(eye, target, up)
        vp = perspective(fov, W / H, 0.5, 4000.0) @ view
        self.ms_fbo.use(); ctx.viewport = (0, 0, W, H)
        ctx.clear(0, 0, 0, 1.0)
        ctx.disable(moderngl.DEPTH_TEST)
        sky = sc["sky"]
        self.bg["top"].value, self.bg["mid"].value, self.bg["bot"].value = sky[0], sky[1], sky[2]
        self.bg["hz"].value = sc.get("hz", 0.45)
        self.bg_vao.render()
        ctx.enable(moderngl.DEPTH_TEST)
        lp = self.lit; lp["cam"].value = tuple(eye)
        for (mesh, model, base, emis, spec, metal, shin) in sc["objects"]:
            lp["mvp"].write(mb(vp @ model)); lp["model"].write(mb(model))
            lp["base"].value, lp["emis"].value = tuple(base), tuple(emis)
            lp["spec_k"].value, lp["metal"].value, lp["shin"].value = spec, metal, shin
            self.meshes[mesh].render()
        tris = sc.get("tris")
        if tris is not None and len(tris):
            ctx.enable(moderngl.BLEND); ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
            ctx.depth_mask = False
            data = tris.astype("f4").tobytes()
            if len(data) > self.line_buf.size: self.line_buf.orphan(len(data))
            self.line_buf.write(data)
            self.flat["vp"].write(mb(vp))
            self.line_vao.render(vertices=len(tris))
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
        fr = np.frombuffer(self.out_fbo.read(components=3), np.uint8).reshape(H, W, 3)[::-1].copy()
        return fr, vp


# ------------------------------------------------------------------ billboards (particules, flèches)
class Tris:
    def __init__(self, eye, target, up=(0, 0, 1)):
        f = np.array(target, "f4") - np.array(eye, "f4"); f /= np.linalg.norm(f)
        r = np.cross(f, up); r /= np.linalg.norm(r); u = np.cross(r, f)
        self.r, self.u, self.out = r, u, []
    def quad(self, c, sx, sy, col, ang=0.0):
        c = np.array(c, "f4"); ca, sa = math.cos(ang), math.sin(ang)
        ax = (self.r * ca + self.u * sa) * sx; ay = (-self.r * sa + self.u * ca) * sy
        p = [c - ax - ay, c + ax - ay, c + ax + ay, c - ax + ay]
        for k in (0, 1, 2, 0, 2, 3): self.out.append([*p[k], *col])
    def blob(self, c, s, col, n=14):  # disque doux : éventail, alpha 1 au centre -> 0 au bord
        c = np.array(c, "f4"); rim = (*col[:3], 0.0)
        pts = [c + (self.r * math.cos(2 * math.pi * k / n) + self.u * math.sin(2 * math.pi * k / n)) * s for k in range(n + 1)]
        for k in range(n):
            self.out.append([*c, *col]); self.out.append([*pts[k], *rim]); self.out.append([*pts[k + 1], *rim])
    def seg(self, a, b, w, col):
        a, b = np.array(a, "f4"), np.array(b, "f4"); d = b - a
        L = np.linalg.norm(d) + 1e-6; d /= L
        n = np.cross(d, np.cross(self.r, self.u)); n = n / (np.linalg.norm(n) + 1e-6) * w / 2
        p = [a - n, b - n, b + n, a + n]
        for k in (0, 1, 2, 0, 2, 3): self.out.append([*p[k], *col])
    def arrow(self, a, b, w, col):
        a, b = np.array(a, "f4"), np.array(b, "f4"); d = b - a; L = np.linalg.norm(d); d /= L
        h = min(L * 0.35, w * 3.2)
        self.seg(a, b - d * h * 0.9, w, col)
        n = np.cross(d, np.cross(self.r, self.u)); n /= np.linalg.norm(n)
        tip, l, r = b, b - d * h + n * h * 0.6, b - d * h - n * h * 0.6
        for p in (tip, l, r): self.out.append([*p, *col])
    def arr(self):
        return np.array(self.out, "f4") if self.out else None


# ------------------------------------------------------------------ fusée
WHITE = (0.80, 0.82, 0.86); DARK = (0.10, 0.11, 0.13); GREY = (0.32, 0.34, 0.38); SOOT = (0.22, 0.20, 0.19)
ORANGE_E = (3.2, 1.5, 0.45); BLUE_E = (0.9, 1.3, 2.4)

def stage_objects(M, fins=0.0, legs=0.0, flames=0, flame_len=1.0, t=0.0, soot=0.0):
    """M : matrice monde de l'étage (origine = base, axe z). Renvoie les objets."""
    body = tuple(np.array(WHITE) * (1 - soot) + np.array(SOOT) * soot)
    ob = [("stage", M, body, (0, 0, 0), 0.35, 0.0, 30.0), ("band", M, DARK, (0, 0, 0), 0.3, 0.0, 30.0)]
    pos9 = [(0.0, 0.0)] + [(0.11 * math.cos(k * math.pi / 4), 0.11 * math.sin(k * math.pi / 4)) for k in range(8)]
    for (x, y) in pos9:
        ob.append(("bell", M @ T(x, y, 0.0), (0.18, 0.17, 0.17), (0, 0, 0), 0.6, 0.6, 40.0))
    # ailerons en grille (X), repliés à plat contre le corps puis déployés à l'horizontale
    for k in range(4):
        a = math.pi / 4 + k * math.pi / 2
        ang = (1 - fins) * (-math.pi / 2)
        Mb = M @ RZ(a) @ T(0.18, 0, 4.02) @ RY(ang) @ T(0.095, 0, 0)  # repère de l'aileron (x vers l'extérieur)
        L, Wd, th = 0.19, 0.17, 0.026
        cf = (0.36, 0.37, 0.40)
        for yy in (-Wd / 2, Wd / 2):   # cadre
            ob.append(("box", Mb @ T(0, yy, 0) @ Sx(L, 0.012, th), cf, (0, 0, 0), 0.5, 0.6, 30.0))
        for xx in (-L / 2, L / 2):
            ob.append(("box", Mb @ T(xx, 0, 0) @ Sx(0.012, Wd, th), cf, (0, 0, 0), 0.5, 0.6, 30.0))
        for q in (-1, 0, 1):           # treillis diagonal
            ob.append(("box", Mb @ T(q * L / 4, 0, 0) @ RZ(0.785) @ Sx(0.006, Wd * 1.3, th * 0.9), cf, (0, 0, 0), 0.4, 0.6, 30.0))
            ob.append(("box", Mb @ T(q * L / 4, 0, 0) @ RZ(-0.785) @ Sx(0.006, Wd * 1.3, th * 0.9), cf, (0, 0, 0), 0.4, 0.6, 30.0))
    # jambes : charnière en bas, repliées vers le haut le long du corps, dépliées vers le bas-extérieur
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        th = legs * math.radians(148)
        Ml = M @ RZ(a) @ T(0.19, 0, 0.18) @ RY(th) @ T(0, 0, 0.55) @ Sx(0.05, 0.09, 1.1)
        ob.append(("box", Ml, DARK, (0, 0, 0), 0.3, 0.2, 20.0))
    if flames:
        fl = pos9[:1] if flames == 1 else (pos9[:1] + [pos9[1], pos9[5]] if flames == 3 else pos9)
        for i, (x, y) in enumerate(fl):
            jit = 1.0 + 0.08 * math.sin(t * 47 + i * 2.1) + 0.05 * math.sin(t * 83 + i)
            Mfl = M @ T(x, y, -0.17) @ Sx(1.0, 1.0, flame_len * jit)
            ob.append(("flame", Mfl, (1.0, 0.6, 0.2), ORANGE_E, 0.0, 0.0, 1.0))
            ob.append(("flame", M @ T(x, y, -0.17) @ Sx(0.55, 0.55, 0.45 * flame_len * jit), (1, 1, 1), BLUE_E, 0, 0, 1))
    return ob

def full_rocket(M, t, flame=True):
    ob = stage_objects(M, flames=9 if flame else 0, flame_len=1.6, t=t)
    M2 = M @ T(0, 0, 4.2)
    ob += [("s2", M2, WHITE, (0, 0, 0), 0.35, 0, 30.0), ("fairing", M2 @ T(0, 0, 1.5), WHITE, (0, 0, 0), 0.4, 0, 40.0)]
    return ob

def ocean(z=0.0, col=(0.03, 0.10, 0.20)):
    return [("box", T(0, 0, z - 0.5) @ Sx(5000, 5000, 1.0), col, (0, 0, 0), 0.25, 0.0, 60.0)]

def ground(z=0.0):
    return [("box", T(0, 0, z - 0.5) @ Sx(5000, 5000, 1.0), (0.10, 0.13, 0.12), (0, 0, 0), 0.05, 0, 10.0)]

def pad(x=0.0, y=0.0):
    return [("box", T(x, y, 0.06) @ Sx(3.0, 3.0, 0.12), (0.30, 0.31, 0.33), (0, 0, 0), 0.1, 0, 10.0)]

def barge(x=0.0, y=0.0):
    ob = [("box", T(x, y, 0.15) @ Sx(5.0, 3.2, 0.5), (0.20, 0.22, 0.25), (0, 0, 0), 0.2, 0.2, 20.0),
          ("box", T(x, y, 0.41) @ Sx(4.8, 3.0, 0.02), (0.28, 0.30, 0.33), (0, 0, 0), 0.1, 0, 10.0)]
    for s in (-1, 1):  # parois latérales
        ob.append(("box", T(x, y + s * 1.55, 0.55) @ Sx(4.6, 0.1, 0.3), (0.85, 0.62, 0.18), (0, 0, 0), 0.2, 0, 20.0))
    ob.append(("box", T(x, y, 0.425) @ RZ(0.6) @ Sx(2.0, 0.12, 0.012), (0.9, 0.9, 0.9), (0, 0, 0), 0.1, 0, 10))
    ob.append(("box", T(x, y, 0.425) @ RZ(-0.6) @ Sx(2.0, 0.12, 0.012), (0.9, 0.9, 0.9), (0, 0, 0), 0.1, 0, 10))
    return ob


# ------------------------------------------------------------------ textes
BLUE = (47, 128, 255); NAVY = (14, 22, 40); RED = (235, 64, 52)

def rrect(d, box, r, fill):
    d.rounded_rectangle(box, r, fill=fill)

class Overlay:
    def __init__(self):
        self.img = Image.new("RGBA", (W, H), (0, 0, 0, 0)); self.d = ImageDraw.Draw(self.img)
    def title(self, small, big_lines, y=250, a=1.0, x=70):
        d = self.d; A = int(255 * a)
        f1, f2 = F(FONT_BOLD, 50), F(FONT_BOLD, 92)
        if small:
            d.ellipse((x, y + 14, x + 26, y + 40), fill=(*RED, A))
            d.text((x + 40, y), small, font=f1, fill=(255, 255, 255, A))
            y += 72
        for ln in big_lines:
            w = d.textlength(ln, font=f2)
            rrect(d, (x - 14, y - 6, x + w + 18, y + 104), 8, (255, 255, 255, A))
            d.text((x, y - 4), ln, font=f2, fill=(10, 12, 16, A))
            y += 112
    def center_box(self, small, big, y=330, a=1.0):
        d = self.d; A = int(255 * a)
        f1, f2 = F(FONT_BOLD, 48), F(FONT_BOLD, 84)
        w1 = d.textlength(small, font=f1); d.text(((W - w1) / 2, y), small, font=f1, fill=(255, 255, 255, A))
        w2 = d.textlength(big, font=f2)
        rrect(d, ((W - w2) / 2 - 20, y + 64, (W + w2) / 2 + 20, y + 170), 10, (255, 255, 255, A))
        d.text(((W - w2) / 2, y + 66), big, font=f2, fill=(10, 12, 16, A))
    def pill(self, x, y, parts, a=1.0, anchor="l"):
        """parts : [(texte, surligné?)] ; pastille sombre avec point bleu."""
        d = self.d; A = int(255 * a); f = F(FONT_BOLD, 40)
        w = 58 + sum(d.textlength(p, font=f) + (16 if h else 0) for p, h in parts) + 8 * (len(parts) - 1)
        if anchor == "c": x = x - w / 2
        x = min(max(24, x), W - 24 - w)
        rrect(d, (x, y, x + w, y + 66), 33, (*NAVY, int(A * 0.92)))
        d.ellipse((x + 18, y + 22, x + 40, y + 44), fill=(*BLUE, A))
        cx = x + 54
        for p, h in parts:
            tw = d.textlength(p, font=f)
            if h:
                rrect(d, (cx - 4, y + 10, cx + tw + 12, y + 56), 6, (255, 255, 255, A))
                d.text((cx + 4, y + 11), p, font=f, fill=(10, 12, 16, A)); cx += tw + 16
            else:
                d.text((cx, y + 11), p, font=f, fill=(255, 255, 255, A)); cx += tw
            cx += 8
    def text(self, x, y, s, size=40, col=(255, 255, 255), a=1.0, anchor="l"):
        f = F(FONT_BOLD, size); w = self.d.textlength(s, font=f)
        if anchor == "c": x -= w / 2
        self.d.text((x, y), s, font=f, fill=(*col, int(255 * a)), stroke_width=3, stroke_fill=(0, 0, 0, int(160 * a)))
    def caption(self, words, cur, y=1270):
        """words : liste de mots de la ligne ; cur : index du mot courant (-1 aucun)."""
        d = self.d; f = F(FONT_BOLD, 66)
        sp = d.textlength(" ", font=f)
        lines, line, wsum = [], [], 0
        for i, w_ in enumerate(words):
            tw = d.textlength(w_, font=f)
            if line and wsum + sp + tw > W - 160:
                lines.append(line); line, wsum = [], 0
            line.append((i, w_, tw)); wsum += tw + (sp if len(line) > 1 else 0)
        if line: lines.append(line)
        for li, ln in enumerate(lines):
            tot = sum(t for _, _, t in ln) + sp * (len(ln) - 1)
            x = (W - tot) / 2; yy = y + li * 84
            for i, w_, tw in ln:
                if i == cur:
                    rrect(d, (x - 10, yy + 2, x + tw + 10, yy + 80), 10, (*BLUE, 255))
                d.text((x, yy), w_, font=f, fill=(255, 255, 255, 255), stroke_width=4 if i != cur else 0,
                       stroke_fill=(0, 0, 0, 200))
                x += tw + sp
    def apply(self, fr):
        a = np.array(self.img).astype("f4") / 255
        f = fr.astype("f4") / 255
        return (np.clip(f * (1 - a[..., 3:4]) + a[..., :3] * a[..., 3:4], 0, 1) * 255).astype(np.uint8)


def make_chunks(words, max_chars=22):
    """Groupe les mots en lignes de sous-titres ; coupe sur ponctuation, « Problème », ou longueur."""
    chunks, cur = [], []
    for i, w in enumerate(words):
        if cur and (w["w"] in ("Problème", "Alors", "Tu") or sum(len(words[j]["w"]) + 1 for j in cur) + len(w["w"]) > max_chars):
            chunks.append(cur); cur = []
        cur.append(i)
    if cur: chunks.append(cur)
    return chunks

NUM = {"un": "1", "deux": "2", "trois": "3", "quatre": "4", "cinq": "5"}
