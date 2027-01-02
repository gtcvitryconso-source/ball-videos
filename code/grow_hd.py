#!/usr/bin/env python3
"""
grow « HD » : même jeu que grow (la bille grossit à chaque rebond ; sortira-t-elle ?) avec un rendu plus riche,
inspiré des rendus 3D « réalistes » qui marchent sur TikTok :
  - lumière de fin de journée (soleil chaud + sol bleu-vert profond), étalonnage chaud
  - sol miroir (reflet de la bille et de l'anneau) + ondes qui partent de chaque impact
  - anneau en or métallique avec bloom, bille brillante saturée
  - gerbes d'étincelles aux impacts, traînée lumineuse, léger flou de mouvement
  - titres blancs/jaunes contourés (style sous-titre TikTok), jauge ronde « SIZE » façon compteur de vitesse
Le son est identique à grow (rebonds, fin) : pas de tic régulier, pas de whoosh.

Usage : python3 code/grow_hd.py --seed 7 --out test.mp4 [--want escaped|trapped]
"""
import argparse, math, os, random, subprocess, tempfile, json, sys
import numpy as np
import moderngl
from PIL import Image, ImageDraw, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio3d as S3
from studio3d import (W, H, FPS, F, FONT_BOLD, FONT_SEMI, FONT_MONO, Audio, T, S, RZ, mb, perspective, look_at,
                      torus_mesh)
from grow_evo import EvoRenderer, trail_lines

YEL = (214, 240, 70)          # jaune-vert des titres (comme le mot surligné de la vidéo de référence)
WHITE = (255, 255, 255)
BALLS = {"orange": (1.0, 0.36, 0.08), "coral": (1.0, 0.25, 0.30), "lime": (0.45, 0.95, 0.15),
         "cyan": (0.10, 0.75, 1.0), "violet": (0.62, 0.30, 1.0)}
GOLD = (1.0, 0.72, 0.30)

# sol : dégradé bleu-vert + ondes d'impact + ombres (remplace le shader du sol de studio3d)
FS_FLOOR = """
#version 330
uniform vec3 bg_a; uniform vec3 bg_b; uniform vec2 center; uniform float R; uniform vec3 ring_tint;
uniform int n_sh; uniform vec4 sh[24]; uniform vec2 sh_off; uniform float table; uniform float plate_a;
uniform int n_rip; uniform vec4 rip[8]; uniform float tnow;
in vec3 wpos; in vec3 wn; out vec4 o;
void main(){
  vec2 p=wpos.xy; float r=length(p-center);
  vec3 c=mix(bg_b,bg_a,smoothstep(0.0,16.0,r));
  c+=ring_tint*0.06*exp(-r*r/(R*R*1.2));
  // petites vaguelettes permanentes (eau calme)
  float w=sin(p.x*2.1+tnow*1.3)*sin(p.y*1.7-tnow*1.1)+0.6*sin((p.x+p.y)*3.3+tnow*2.0);
  c*=1.0+0.035*w;
  // ondes circulaires à chaque impact
  for(int i=0;i<n_rip;i++){ float age=rip[i].z; float d=length(p-rip[i].xy); float front=age*4.0;
     float band=exp(-pow((d-front)*2.2,2.0))*exp(-age*1.6);
     c+=vec3(1.0,0.85,0.6)*band*0.2*rip[i].w; }
  float shade=1.0;
  for(int i=0;i<n_sh;i++){ vec2 sp=sh[i].xy+sh_off*sh[i].z; float d=length(p-sp);
     shade*=mix(0.35,1.0,smoothstep(sh[i].w*0.45,sh[i].w*1.6,d)); }
  o=vec4(c*shade,plate_a);}"""


class HDRenderer(EvoRenderer):
    def __init__(self):
        super().__init__()
        self.plate = self.ctx.program(vertex_shader=S3.VS, fragment_shader=FS_FLOOR)
        Sz = 60.0
        pl = np.array([-Sz, -Sz, 0, 0, 0, 1, Sz, -Sz, 0, 0, 0, 1, Sz, Sz, 0, 0, 0, 1,
                       -Sz, -Sz, 0, 0, 0, 1, Sz, Sz, 0, 0, 0, 1, -Sz, Sz, 0, 0, 0, 1], "f4")
        self.plate_vao = self.ctx.vertex_array(self.plate, [(self.ctx.buffer(pl.tobytes()), "3f 3f", "in_pos", "in_norm")])

    def set_ripples(self, rips, tnow):
        p = self.plate
        p["tnow"].value = tnow
        p["n_rip"].value = len(rips)
        if rips:
            arr = np.zeros((8, 4), "f4"); arr[:len(rips)] = rips[-8:]
            p["rip"].write(arr.tobytes())


def stroke_layer(items):
    """Texte contouré noir + ombre portée (lisible sur tout fond). items: (texte, police, couleur, y, x|None)."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for it in items:
        txt, fnt, col, y = it[:4]
        sw = max(3, fnt.size // 14)
        x = it[4] if len(it) > 4 and it[4] is not None else (W - d.textlength(txt, font=fnt)) / 2
        d.text((x, y), txt, font=fnt, fill=(*col, 255), stroke_width=sw, stroke_fill=(10, 14, 24, 255))
    sh = np.array(img.filter(ImageFilter.GaussianBlur(12))).astype("f4")[..., 3:4] / 255 * 0.55
    a = np.array(img).astype("f4") / 255
    rgb = a[..., :3] * a[..., 3:4]; al = a[..., 3:4]
    return rgb, np.clip(al + sh * (1 - al), 0, 1)


def blend(frame, layer, y0=0, y1=H):
    rgb, al = layer
    f = frame[y0:y1].astype("f4") / 255
    frame[y0:y1] = (np.clip(f * (1 - al[y0:y1]) + rgb[y0:y1], 0, 1) * 255).astype(np.uint8)


def gauge(frame, cx, cy, frac, value, label, pulse):
    """Jauge ronde façon compteur de vitesse : arc vert -> jaune -> rouge, gros chiffre au centre."""
    sz = 250
    img = Image.new("RGBA", (sz, sz), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    r0 = 112
    d.ellipse((sz / 2 - r0, sz / 2 - r0, sz / 2 + r0, sz / 2 + r0), fill=(12, 16, 26, 215))
    a0, a1 = 135, 405
    d.arc((sz / 2 - r0 + 14, sz / 2 - r0 + 14, sz / 2 + r0 - 14, sz / 2 + r0 - 14), a0, a1, fill=(60, 66, 80, 255), width=16)
    fr = max(0.0, min(1.0, frac))
    col = (120, 230, 90) if fr < 0.6 else ((245, 215, 60) if fr < 0.85 else (255, 80, 70))
    if fr > 0.01:
        d.arc((sz / 2 - r0 + 14, sz / 2 - r0 + 14, sz / 2 + r0 - 14, sz / 2 + r0 - 14), a0, a0 + (a1 - a0) * fr, fill=(*col, 255), width=16)
    fv = F(FONT_BOLD, int(62 * (1 + 0.10 * pulse)))
    d.text(((sz - d.textlength(value, font=fv)) / 2, sz / 2 - 50 * (1 + 0.10 * pulse)), value, font=fv, fill=(255, 255, 255, 255))
    fl = F(FONT_SEMI, 28)
    d.text(((sz - d.textlength(label, font=fl)) / 2, sz / 2 + 40), label, font=fl, fill=(200, 205, 215, 255))
    a = np.array(img).astype("f4") / 255
    x0, y0 = int(cx - sz / 2), int(cy - sz / 2)
    f = frame[y0:y0 + sz, x0:x0 + sz].astype("f4") / 255
    frame[y0:y0 + sz, x0:x0 + sz] = (np.clip(f * (1 - a[..., 3:4]) + a[..., :3] * a[..., 3:4], 0, 1) * 255).astype(np.uint8)


def badge(frame, x, y, txt, hot):
    fnt = F(FONT_BOLD, 52)
    img = Image.new("RGBA", (260, 90), (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    w = d.textlength(txt, font=fnt) + 36
    d.rounded_rectangle((0, 0, w, 80), radius=16, fill=(*(YEL if hot else (12, 16, 26)), 230))
    d.text((18, 6), txt, font=fnt, fill=(12, 16, 26, 255) if hot else (255, 255, 255, 255))
    a = np.array(img).astype("f4") / 255
    f = frame[y:y + 90, x:x + 260].astype("f4") / 255
    frame[y:y + 90, x:x + 260] = (np.clip(f * (1 - a[..., 3:4]) + a[..., :3] * a[..., 3:4], 0, 1) * 255).astype(np.uint8)


def grade(fr, yy_sun):
    """Étalonnage « golden hour » : ombres bleutées, hautes lumières chaudes, halo de soleil en haut."""
    f = fr.astype("f4") / 255
    lum = f.mean(2, keepdims=True)
    warm = np.array([1.08, 0.98, 0.84], "f4"); cool = np.array([0.90, 1.00, 1.10], "f4")
    f = f * (cool + (warm - cool) * np.clip(lum * 1.6, 0, 1))
    f += yy_sun
    f = np.clip(f, 0, 1)
    f = f * f * (3 - 2 * f) * 0.35 + f * 0.65      # un peu de contraste (courbe en S douce)
    return (f * 255).astype(np.uint8)


def run(cfg, rr, sink):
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
    r_lim = R * math.sin(gc["gap_half"] * 0.92)          # au-delà, elle ne passe plus par la sortie
    rr.add_mesh("ring_gap", torus_mesh(R, 0.17, gc["gap_half"]))
    col = BALLS[cfg["hd_ball"]]
    title = stroke_layer([("Will It Escape", F(FONT_BOLD, 84), WHITE, 150),
                          ("Before It's Too Big?", F(FONT_BOLD, 84), YEL, 250)])
    yy = np.linspace(0, 1, H, dtype="f4")[:, None, None]
    xx = np.linspace(0, 1, W, dtype="f4")[None, :, None]
    sun = (np.array([0.30, 0.20, 0.08], "f4") * np.exp(-(((yy - 0.02) / 0.22) ** 2 + ((xx - 0.78) / 0.45) ** 2))).astype("f4")
    trail = []
    rips = []
    frames = 0
    shake = 0.0; lastb = 0; pulse = 0.0
    rl = None
    srng = random.Random(2)
    prev = None
    while True:
        for _ in range(8):
            g.step(1 / FPS / 8)
        if g.bounces != lastb:
            shake, lastb, pulse = 0.14, g.bounces, 1.0
            d_ = math.hypot(g.x, g.y) or 1
            rips.append([g.x / d_ * R, g.y / d_ * R, 0.0, 1.0])
        for rp in rips:
            rp[2] += 1 / FPS
        rips = [rp for rp in rips if rp[2] < 2.2][-8:]
        shake *= 0.8; pulse *= 0.82
        vis = math.hypot(g.x, g.y) < R + 7
        ring_o = ("ring_gap", RZ(g.gap_angle()), GOLD, [v * 0.06 for v in GOLD], 1.5, 0.92, 70)
        ball_o = ("sphere", T(g.x, g.y, g.r) @ S(g.r), [v * 0.85 for v in col], [v * 0.10 for v in col], 1.3, 0.15, 110)
        objs = [ring_o] + ([ball_o] if vis else [])
        for s in g.sparks:
            sc_col = tuple(0.6 * a + 0.4 * b for a, b in zip(GOLD, col))
            objs.append(("sphere_lo", T(s[0], s[1], s[2]) @ S(0.05), (0, 0, 0), [v * 2.6 * s[6] for v in sc_col], 0, 0, 10))
        trail.append((g.x, g.y, g.r)); trail = trail[-12:]
        lines = trail_lines(trail, tuple(min(1, v * 0.6) for v in col)) if vis else None   # traînée discrète (additive)
        sc = dict(bg_a=(0.010, 0.025, 0.040), bg_b=(0.07, 0.16, 0.20), R=R, ring_tint=GOLD, objects=objs, lines=lines,
                  shadows=[(g.x, g.y, g.r, g.r)] if vis else [])
        tt = g.t
        push = min(1.0, tt / max(1.0, cfg["target"]))   # lente avancée de la caméra
        eye = (5.0 + 0.6 * math.sin(tt * 0.35), 12.4 - 1.5 * push, 36.0 - 4.0 * push)
        tgt = (0, 0.7, 0)
        eye = (eye[0] + srng.uniform(-1, 1) * shake, eye[1] + srng.uniform(-1, 1) * shake, eye[2])
        rr.set_ripples(rips, tt)
        fr = rr.render_evo(sc, eye, tgt, 30.0, bloom=0.45, reflect=0.2)
        fr = grade(fr, sun)
        if prev is not None:   # léger flou de mouvement
            fr = ((fr.astype(np.uint16) * 3 + prev.astype(np.uint16) * 1) // 4).astype(np.uint8)
        prev = fr.copy()
        blend(fr, title, 110, 380)
        frac = (g.r - gc["r0"]) / max(1e-6, r_lim - gc["r0"])
        gauge(fr, 190, 1560, frac, f"{int(round(100 * min(frac, 1.2)))}%", "SIZE", pulse)
        badge(fr, 330, 1610, f"x{g.bounces}", pulse > 0.3)
        if g.done:
            if rl is None:
                txt, c2 = ("ESCAPED!", YEL) if g.state == "escaped" else ("TOO BIG!", (255, 90, 80))
                rl = stroke_layer([(txt, F(FONT_BOLD, 140), c2, 1280)])
            blend(fr, rl, 1230, 1480)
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


def generate(seed, out_path, want=None):
    cfg = S3.make_cfg("grow", seed)
    cfg["hd_ball"] = random.Random(seed * 7 + 1).choice(list(BALLS))
    if want: cfg["want"] = want
    rr = HDRenderer()
    tmp = tempfile.mkdtemp()
    vid, wav = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "19", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    au, info = run(cfg, rr, lambda fr: p.stdin.write(fr.tobytes()))
    p.stdin.close(); p.wait()
    au.save(wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-shortest", out_path], check=True)
    info.update(game="grow", style="hd", seed=seed, duration=round(au.dur, 2))
    with open(os.path.splitext(out_path)[0] + ".json", "w") as fh:
        json.dump(info, fh, indent=2)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="grow_hd.mp4")
    ap.add_argument("--want", choices=["escaped", "trapped"])
    a = ap.parse_args()
    print(json.dumps(generate(a.seed, a.out, a.want)))
