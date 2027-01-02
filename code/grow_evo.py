#!/usr/bin/env python3
"""
grow « evolution » : même jeu que grow (la bille grossit à chaque rebond, sortira-t-elle ?),
mais chaque rebond débloque une étape graphique, avec un gros titre « STEP N / + NOM ».
Inspiré du format « à chaque dépassement, un effet de rendu en plus » (pixel -> low poly -> ... -> motion blur).

Usage : python3 code/grow_evo.py --seed 7 --out test.mp4 [--want escaped|trapped]
"""
import argparse, math, os, random, subprocess, tempfile, json, sys
import numpy as np
import moderngl
from PIL import Image, ImageDraw

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import studio3d as S3
from studio3d import (W, H, FPS, PAL, TXT, SUBTXT, F, FONT_BOLD, FONT_SEMI, FONT_MONO, srgb, text_layer, blend,
                      fmt_time, Audio, T, S, RZ, mb, perspective, look_at, sphere_mesh, torus_mesh)

# étapes, de la plus brute à la plus riche (la dernière est toujours atteinte au dernier rebond)
# 8 étapes bien contrastées (chacune ajoute un groupe d'effets ; la dernière tombe au dernier rebond)
STEPS = [
    ("PIXEL ART", "8-bit, like 1985", ["pixel"]),
    ("LOW POLY", "simple 3D shapes", ["lowpoly"]),
    ("SMOOTH SHADING", "soft light + highlights", ["smooth", "spec"]),
    ("SHADOWS", "it touches the ground", ["shadow"]),
    ("GOLD & GLOW", "real metal that shines", ["metal", "bloom"]),
    ("REFLECTIONS", "a mirror floor", ["reflect"]),
    ("PARTICLES", "sparks + light trail", ["particles", "trail"]),
    ("GOLDEN HOUR", "sunset + motion blur", ["golden", "mblur"]),
]


FS_PLATE_A = S3.FS_PLATE.replace("uniform float table;", "uniform float table; uniform float plate_a;") \
                        .replace("o=vec4(c*shade,1.0);", "o=vec4(c*shade,plate_a);")


def facet(data):
    """Normales par face (rendu « low poly » à facettes)."""
    v = data.reshape(-1, 3, 6).copy()
    n = np.cross(v[:, 1, :3] - v[:, 0, :3], v[:, 2, :3] - v[:, 0, :3])
    n /= np.linalg.norm(n, axis=1, keepdims=True) + 1e-9
    # orienter vers l'extérieur (les normales d'origine donnent le bon côté)
    sgn = np.sign((n * v[:, :, 3:].mean(1)).sum(1, keepdims=True)); sgn[sgn == 0] = 1
    v[:, :, 3:] = (n * sgn)[:, None, :]
    return v.reshape(-1)


class EvoRenderer(S3.Renderer):
    def __init__(self):
        super().__init__()
        self.plate = self.ctx.program(vertex_shader=S3.VS, fragment_shader=FS_PLATE_A)
        Sz = 60.0
        pl = np.array([-Sz, -Sz, 0, 0, 0, 1, Sz, -Sz, 0, 0, 0, 1, Sz, Sz, 0, 0, 0, 1,
                       -Sz, -Sz, 0, 0, 0, 1, Sz, Sz, 0, 0, 0, 1, -Sz, Sz, 0, 0, 0, 1], "f4")
        self.plate_vao = self.ctx.vertex_array(self.plate, [(self.ctx.buffer(pl.tobytes()), "3f 3f", "in_pos", "in_norm")])
        self.add_mesh("sphere_facet", facet(sphere_mesh(9, 5)))

    def draw_objects(self, vp, eye, objs, mirror=False):
        lp = self.lit
        lp["cam"].value = tuple(eye)
        M = np.diag([1, 1, -1, 1]).astype("f4")
        for (mesh, model, base, emis, spec, metal, shin) in objs:
            m = M @ model if mirror else model
            lp["mvp"].write(mb(vp @ m)); lp["model"].write(mb(m))
            lp["base"].value, lp["emis"].value = tuple(base), tuple(emis)
            lp["spec_k"].value, lp["metal"].value, lp["shin"].value = spec, metal, shin
            self.meshes[mesh].render()

    def render_evo(self, sc, eye, target, fov=30.0, bloom=0.0, reflect=0.0):
        ctx = self.ctx
        vp = perspective(fov, W / H, 1.0, 250.0) @ look_at(eye, target)
        self.ms_fbo.use(); ctx.viewport = (0, 0, W, H)
        ctx.clear(*sc["bg_a"], 1.0); ctx.enable(moderngl.DEPTH_TEST)
        if reflect > 0:   # objets en miroir sous le sol, puis sol semi-transparent par-dessus
            self.draw_objects(vp, eye, [o for o in sc["objects"] if o[0] != "sphere_lo"], mirror=True)
            ctx.enable(moderngl.BLEND); ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE_MINUS_SRC_ALPHA
        p = self.plate
        p["mvp"].write(mb(vp)); p["model"].write(mb(np.eye(4, dtype="f4")))
        p["bg_a"].value, p["bg_b"].value = sc["bg_a"], sc["bg_b"]
        p["center"].value = (0.0, 0.0); p["R"].value = sc.get("R", 4.0)
        p["ring_tint"].value = sc.get("ring_tint", (0, 0, 0))
        if p.get("table", None) is not None: p["table"].value = 0.0
        p["plate_a"].value = 1.0 - reflect
        sh = sc.get("shadows", [])[:24]
        p["n_sh"].value = len(sh)
        if sh:
            arr = np.zeros((24, 4), "f4"); arr[:len(sh)] = sh
            p["sh"].write(arr.tobytes())
        p["sh_off"].value = (0.35, -0.4)
        self.plate_vao.render()
        ctx.disable(moderngl.BLEND)
        self.draw_objects(vp, eye, sc["objects"])
        lines = sc.get("lines")
        if lines is not None and len(lines):
            ctx.enable(moderngl.BLEND); ctx.blend_func = moderngl.SRC_ALPHA, moderngl.ONE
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


def trail_lines(pts, col):
    """Ruban lumineux derrière la bille (additif), plus fin et plus pâle vers la queue."""
    out = []
    n = len(pts)
    for k in range(n - 1):
        (x0, y0, r0), (x1, y1, r1) = pts[k], pts[k + 1]
        u = (k + 1) / n
        arr = np.zeros(1, dtype=[("a", "f4", 3), ("b", "f4", 3), ("c", "f4", 4)])
        arr["a"] = (x0, y0, r0); arr["b"] = (x1, y1, r1); arr["c"] = (*col, 0.35 * u)
        out.append(S3.line_quads(arr, 2 * r1 * (0.3 + 0.7 * u)))
    return np.concatenate(out) if out else None


def pick_steps(n_bounces):
    """Garde toujours la première et la dernière étape ; répartit le reste si moins de rebonds que d'étapes."""
    n = len(STEPS)
    k = max(2, min(n, n_bounces))
    return sorted(set(round(i * (n - 1) / (k - 1)) for i in range(k)))


def run(cfg, rr, sink):
    import neon3d as N
    best = None
    for k in range(300):   # variante : fin proche de la durée visée ET assez de rebonds pour voir les étapes
        c = N.make_cfg(cfg["seed"] * 1000 + k, "tilt", cfg["target"])
        g = N.GrowingBall(c)
        while not g.done and g.t < cfg["target"] + 6:
            g.step(1 / FPS / 8)
        if g.done and (not cfg.get("want") or g.state == cfg["want"]):
            sc_ = abs(g.end_t - (cfg["target"] - 1.6)) + 0.6 * max(0, 11 - g.bounces) - (0.4 if g.state == "escaped" else 0)
            if best is None or sc_ < best[0]:
                best = (sc_, c, g.bounces)
    gc, nb = best[1], best[2]
    steps = pick_steps(nb)                 # index dans STEPS de chaque palier
    g = N.GrowingBall(gc)
    R = gc["R"]
    rr.add_mesh("ring_gap", torus_mesh(R, 0.15, gc["gap_half"]))
    rr.add_mesh("ring_facet", facet(torus_mesh(R, 0.15, gc["gap_half"], n=22, m=5)))
    col = PAL[cfg["ball_color"]]
    intro = text_layer([("Every Bounce =", F(FONT_BOLD, 76), TXT, 150),
                        ("A Graphics Upgrade", F(FONT_BOLD, 76), srgb(PAL["gold"]), 240)])
    question = text_layer([("Will it escape before it's too big?", F(FONT_SEMI, 38), SUBTXT, 560)], shadow=False)
    layers = {}
    def step_layer(level):
        if level not in layers:
            name, sub = STEPS[steps[level]][:2]
            fs = 86 if len(name) <= 13 else 74
            layers[level] = text_layer([(f"STEP {level + 1}", F(FONT_BOLD, 58), TXT, 120),
                                        (f"+ {name}", F(FONT_BOLD, fs), srgb(PAL["gold"]), 192),
                                        (sub, F(FONT_SEMI, 38), TXT, 292)])
        return layers[level]
    trail = []
    frames = 0
    shake = 0.0; lastb = 0
    rl = None
    srng = random.Random(2)
    prev = None
    flash = 0.0
    level_t = []   # (t, niveau) pour le son
    level = 0
    while True:
        for _ in range(8):
            g.step(1 / FPS / 8)
        if g.bounces != lastb:
            shake, lastb = 0.12, g.bounces
            # palier atteint à ce rebond (réparti sur tous les rebonds, le dernier au dernier rebond)
            new = min(len(steps) - 1, int(round(g.bounces * (len(steps) - 1) / max(1, nb))))
            if new > level:
                level = new; flash = 1.0; level_t.append((g.t, level))
        shake *= 0.8; flash *= 0.78
        on = set(f for st in STEPS[: steps[level] + 1] for f in st[2])
        vis = math.hypot(g.x, g.y) < R + 7
        golden = "golden" in on
        bg_a, bg_b = ((0.05, 0.02, 0.012), (0.30, 0.13, 0.05)) if golden else (cfg["bg_a"], cfg["bg_b"])
        if "lowpoly" not in on:   # 8-bit : fond uni (sinon le dégradé fait des bandes après réduction de palette)
            bg_a = bg_b = (0.03, 0.04, 0.09)
        ring_mesh = "ring_gap" if "smooth" in on else "ring_facet"
        ball_mesh = "sphere" if "smooth" in on else "sphere_facet"
        spec = 1.0 if "spec" in on else 0.0
        if "pixel" in on and "lowpoly" not in on:     # couleurs plates, sans éclairage
            ring_o = (ring_mesh, RZ(g.gap_angle()), (0, 0, 0), [v * 0.9 for v in PAL["gold"]], 0, 0, 10)
            ball_o = (ball_mesh, T(g.x, g.y, g.r) @ S(g.r), (0, 0, 0), [v * 0.85 for v in col], 0, 0, 10)
        else:
            metal = "metal" in on
            ring_o = (ring_mesh, RZ(g.gap_angle()), PAL["gold"] if metal else [v * 0.8 for v in PAL["gold"]],
                      [v * 0.05 for v in PAL["gold"]] if metal else (0, 0, 0), 1.2 * spec if metal else 0.4 * spec,
                      0.9 if metal else 0.0, 60)
            ball_o = (ball_mesh, T(g.x, g.y, g.r) @ S(g.r), [v * 0.8 for v in col],
                      [v * 0.08 for v in col] if metal else (0, 0, 0), spec, 0.3 if metal else 0.0, 80)
        objs = [ring_o] + ([ball_o] if vis else [])
        if "particles" in on:
            for s in g.sparks:
                objs.append(("sphere_lo", T(s[0], s[1], s[2]) @ S(0.045), (0, 0, 0), [v * 1.8 * s[6] for v in PAL["gold"]], 0, 0, 10))
        trail.append((g.x, g.y, g.r)); trail = trail[-14:]
        lines = trail_lines(trail, tuple(min(1, v * 1.2) for v in col)) if ("trail" in on and vis) else None
        sc = dict(bg_a=bg_a, bg_b=bg_b, R=R, ring_tint=PAL["gold"] if "lowpoly" in on else (0, 0, 0), objects=objs, lines=lines,
                  shadows=[(g.x, g.y, g.r, g.r)] if (vis and "shadow" in on) else [])
        eye, tgt = cfg["cam"](g.t)
        eye = (eye[0] + srng.uniform(-1, 1) * shake, eye[1] + srng.uniform(-1, 1) * shake, eye[2])
        fr = rr.render_evo(sc, eye, tgt, 30.0, bloom=0.35 if "bloom" in on else 0.0,
                           reflect=0.42 if "reflect" in on else 0.0)
        if "pixel" in on and "lowpoly" not in on:     # 8-bit : basse résolution + palette réduite
            px = 12
            sm = fr[px // 2::px, px // 2::px]
            bgm = sm.max(2) < 110                      # fond : une seule couleur (pas de bandes du vignettage)
            sm = (sm // 40) * 40 + 20
            sm[bgm] = (18, 22, 48)
            fr = np.repeat(np.repeat(sm, px, 0), px, 1)[:H, :W].astype(np.uint8)
        if golden:   # lumière chaude + halo de soleil en haut
            f = fr.astype("f4")
            f *= np.array([1.10, 0.96, 0.80], "f4")
            yy = np.linspace(0, 1, H, dtype="f4")[:, None, None]
            f += np.array([70, 38, 12], "f4") * np.exp(-((yy - 0.12) / 0.18) ** 2)
            fr = np.clip(f, 0, 255).astype(np.uint8)
        if "mblur" in on and prev is not None:
            fr = ((fr.astype(np.uint16) * 5 + prev.astype(np.uint16) * 4) // 9).astype(np.uint8)
        prev = fr.copy()
        if flash > 0.03:   # éclair blanc bref au changement d'étape
            fr = np.clip(fr.astype("f4") + 90 * flash, 0, 255).astype(np.uint8)
        if g.bounces == 0 and level == 0 and g.t < 0.9:
            blend(fr, intro, 100, 360)
        else:
            blend(fr, step_layer(level), 90, 370)
        hud = Image.new("RGBA", (W, 150), (0, 0, 0, 0)); d = ImageDraw.Draw(hud)
        tdisp = min(g.t, g.end_t or g.t)
        for x, lab, val in ((W * 0.27, "BOUNCES", str(g.bounces)), (W * 0.73, "TIME", fmt_time(tdisp))):
            d.text((x - d.textlength(lab, font=F(FONT_SEMI, 26)) / 2, 8), lab, font=F(FONT_SEMI, 26), fill=(*SUBTXT, 255))
            d.text((x - d.textlength(val, font=F(FONT_MONO, 60)) / 2, 40), val, font=F(FONT_MONO, 60), fill=(*TXT, 255))
        a = np.array(hud).astype("f4") / 255
        y0 = cfg["hud_y"]
        f_ = fr[y0:y0 + 150].astype("f4") / 255
        fr[y0:y0 + 150] = (np.clip(f_ * (1 - a[..., 3:4]) + a[..., :3] * a[..., 3:4], 0, 1) * 255).astype(np.uint8)
        if not g.done:
            blend(fr, question, 540, 620)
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
    for t, lv in level_t:   # petite note montante à chaque nouvelle étape (liée au rebond, pas régulière)
        au.tone(t + 0.02, S3.SCALE[min(lv, len(S3.SCALE) - 1)] * 2, 0.5, 0.12, 7)
    return au, dict(result=g.state, bounces=g.bounces, steps=[STEPS[i][0] for i in steps])


def generate(seed, out_path, want=None):
    cfg = S3.make_cfg("grow", seed)
    cfg["target"] = max(cfg["target"], 11.0)   # un peu plus long : laisser le temps de voir chaque étape
    if want: cfg["want"] = want
    rr = EvoRenderer()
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
    info.update(game="grow_evo", seed=seed, duration=round(au.dur, 2))
    with open(os.path.splitext(out_path)[0] + ".json", "w") as fh:
        json.dump(info, fh, indent=2)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--out", default="grow_evo.mp4")
    ap.add_argument("--want", choices=["escaped", "trapped"])
    a = ap.parse_args()
    print(json.dumps(generate(a.seed, a.out, a.want)))
