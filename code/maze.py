#!/usr/bin/env python3
"""
Jeu « maze » : de l'eau coule d'un réservoir dans un labyrinthe circulaire,
jusqu'à l'unique sortie, puis se vide (vidéo ≈ 60 s, 30 i/s).

Le fluide est une simulation de particules (SPH, relaxation double densité de Clavet
et al. 2005) : gravité, inertie, éclaboussures et pression. Comme la source est en haut,
la pression pousse l'eau vers le haut dans les chambres voisines (vases communicants)
jusqu'à trouver le chemin. La pression est visible : plus l'eau est comprimée, plus
elle fonce.

Usage :
  python3 code/maze.py --seed 3 --out test.mp4
"""
import argparse, heapq, json, math, os, random, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

import wave
from PIL import ImageFont

# helpers autonomes (pas besoin d'OpenGL pour ce jeu)
W, H, FPS, SR = 1080, 1920, 30, 44100
_HERE = os.path.dirname(os.path.abspath(__file__))
def _font(sys_path, name):
    return sys_path if os.path.exists(sys_path) else os.path.join(_HERE, "fonts", name)
FONT_BOLD = _font("/usr/share/fonts/opentype/inter/Inter-Bold.otf", "Inter-Bold.otf")
FONT_SEMI = _font("/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "Inter-SemiBold.otf")
TXT = (242, 236, 226)
SUBTXT = (150, 160, 185)
_fonts = {}
def F(path, size):
    if (path, size) not in _fonts:
        _fonts[(path, size)] = ImageFont.truetype(path, size)
    return _fonts[(path, size)]


def text_layer(items):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for it in items:
        txt, fnt, col, y = it[:4]
        x = it[4] if len(it) > 4 and it[4] is not None else (W - d.textlength(txt, font=fnt)) / 2
        d.text((x, y), txt, font=fnt, fill=(*col, 255))
    a = np.array(img).astype("f4") / 255
    sh = np.array(img.filter(ImageFilter.GaussianBlur(10))).astype("f4")[..., 3:4] / 255 * 0.6
    al = a[..., 3:4]
    return a[..., :3] * al, np.clip(al + sh * (1 - al), 0, 1)


def blend(frame, layer, y0=0, y1=H):
    rgb, al = layer
    f = frame[y0:y1].astype("f4") / 255
    frame[y0:y1] = (np.clip(f * (1 - al[y0:y1]) + rgb[y0:y1], 0, 1) * 255).astype(np.uint8)


class Audio:
    def __init__(self, dur):
        self.buf = np.zeros(int((dur + 3) * SR), "f4"); self.dur = dur
    def tone(self, t, f, L, amp, decay, harm=0.2):
        st = int(t * SR); tt = np.arange(int(L * SR)) / SR
        w = (np.sin(2 * np.pi * f * tt) + harm * np.sin(4 * np.pi * f * tt)) * np.exp(-tt * decay) * amp
        e = min(len(w), len(self.buf) - st)
        if e > 0: self.buf[st:st + e] += w[:e]
    def noise(self, t, L, amp, decay, lp=0.0, seed=0):
        st = int(t * SR); n = int(L * SR)
        x = np.random.default_rng(seed).normal(0, 1, n).astype("f4")
        if lp > 0:
            k = int(lp); x = np.convolve(x, np.ones(k) / k, "same") * math.sqrt(k)
        env = np.minimum(1, np.minimum(np.arange(n) / SR / 1.0, (n - np.arange(n)) / SR / 1.0))
        x *= env * amp
        e = min(n, len(self.buf) - st)
        if e > 0: self.buf[st:st + e] += x[:e]
    def save(self, path):
        out = self.buf[:int(self.dur * SR)]
        pk = np.max(np.abs(out)) or 1
        out = np.tanh(out / pk * 1.1) * 0.8
        with wave.open(path, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
            w.writeframes((out * 32767).astype(np.int16).tobytes())

FS = 2                      # taille d'une case de la grille fine (px)
GW, GH = W // FS, H // FS
WALL = 14                   # épaisseur des murs (px)
# ------------------------------------------------------------------ géométrie : labyrinthe circulaire
class Layout:
    CX, CY = W // 2, 880
    RINGS, R0, DR = 7, 60, 54      # anneaux concentriques
    CW = 36                        # largeur d'un couloir (px)
    RMAX = R0 + (RINGS - 1) * DR
    Y0 = CY - RMAX - 30
    Y1 = CY + RMAX + 30
    tank = (W // 2 - 150, 250, W // 2 + 150, 360)     # intérieur du réservoir
    pool = (170, 1380, 910, 1490)
    drain_w = 44

    def nsec(self, r):
        return max(6, int(2 * math.pi * (self.R0 + r * self.DR) / 70))

    def ang(self, r, k):
        return 2 * math.pi * k / self.nsec(r) - math.pi / 2

    def P(self, r, k):
        rad = self.R0 + r * self.DR; a = self.ang(r, k)
        return (self.CX + rad * math.cos(a), self.CY + rad * math.sin(a))


def make_corridors(rng, L):
    """Labyrinthe circulaire parfait (DFS sur anneaux + rayons) + quelques boucles.
    Entrée en haut de l'anneau extérieur, sortie en bas de l'anneau extérieur."""
    adj = {}
    for r in range(L.RINGS):
        n = L.nsec(r)
        for k in range(n):
            adj.setdefault((r, k), [])
            v = (r, (k + 1) % n); adj[(r, k)].append(v); adj.setdefault(v, []).append((r, k))
            if r + 1 < L.RINGS:
                w = (r + 1, int(round(k * L.nsec(r + 1) / n)) % L.nsec(r + 1))
                adj[(r, k)].append(w); adj.setdefault(w, []).append((r, k))
    start = (L.RINGS - 1, 0)
    seen = {start}; stack = [start]; links = []; depth = {start: 0}
    while stack:
        u = stack[-1]
        nb = [v for v in adj[u] if v not in seen]
        if not nb:
            stack.pop(); continue
        v = rng.choice(nb); seen.add(v); stack.append(v); links.append((u, v)); depth[v] = depth[u] + 1
    for u in adj:
        for v in adj[u]:
            if u < v and rng.random() < 0.03:
                links.append((u, v))
    n = L.nsec(L.RINGS - 1)
    bottom = [(L.RINGS - 1, k) for k in range(n) if abs(k - n / 2) <= n * 0.12]
    exit_cell = max(bottom, key=lambda u: depth[u] + rng.uniform(0, 4))
    return dict(start=start, links=links, exit=exit_cell)


def link_points(L, u, v):
    if u[0] == v[0]:                       # arc sur un anneau
        r = u[0]; rad = L.R0 + r * L.DR
        a1, a2 = L.ang(*u), L.ang(*v)
        if abs(a2 - a1) > math.pi:
            a2 += 2 * math.pi if a2 < a1 else -2 * math.pi
        m = max(3, int(abs(a2 - a1) * rad / 10))
        return [(L.CX + rad * math.cos(a1 + (a2 - a1) * t / m), L.CY + rad * math.sin(a1 + (a2 - a1) * t / m)) for t in range(m + 1)]
    return [L.P(*u), L.P(*v)]              # rayon entre deux anneaux


def draw_geometry(L, M, ss=2):
    """Le sol (couloirs) est dessiné ; les murs sont l'anneau autour du sol."""
    floor = Image.new("L", (W * ss, H * ss), 0)
    d = ImageDraw.Draw(floor)
    S_ = lambda pt: (pt[0] * ss, pt[1] * ss)
    cw = L.CW * ss

    def dot(pt, w=cw):
        x, y = S_(pt); d.ellipse([x - w / 2, y - w / 2, x + w / 2, y + w / 2], fill=255)

    def line(a, b, w=cw):
        d.line([S_(a), S_(b)], fill=255, width=int(w)); dot(a, w); dot(b, w)

    for a, b in M["links"]:
        pts = link_points(L, a, b)
        for q1, q2 in zip(pts[:-1], pts[1:]):
            line(q1, q2)
    # réservoir + tuyau d'arrivée
    tx1, ty1, tx2, ty2 = L.tank
    entry_x, ey = L.P(*M["start"])
    pw = 40
    d.rectangle([S_((tx1, ty1 - 30)), S_((tx2, ty2))], fill=255)
    line((entry_x, ty2 - 10), (entry_x, ey), pw)
    # sortie -> bassin avec bonde
    exit_x, oy = L.P(*M["exit"])
    px1, py1, px2, py2 = L.pool
    line((exit_x, oy), (exit_x, py1 + 10), pw)
    d.rounded_rectangle([S_((px1, py1)), S_((px2, py2))], radius=20 * ss, fill=255)
    dx = (px1 + px2) / 2 if abs((px1 + px2) / 2 - exit_x) > 120 else (px1 + 90 if exit_x > W / 2 else px2 - 90)
    d.rectangle([S_((dx - L.drain_w / 2, py2 - 5)), S_((dx + L.drain_w / 2, py2 + 70))], fill=255)
    floor = np.array(floor.resize((W, H), Image.LANCZOS)).astype("f4") / 255
    inside = floor > 0.5
    ring = ndimage.distance_transform_edt(~inside)
    wall = np.clip((WALL + 0.5 - ring) / 1.5, 0, 1) * (~inside)
    wall[ty1 - 60:ty1 - 28, :] *= np.linspace(1, 0, 32)[:, None] * 0 + 1   # bord du réservoir ouvert
    # le réservoir est ouvert en haut
    open_top = np.zeros_like(wall); open_top[:ty1 - 28, tx1:tx2 + 1] = 1
    wall = wall * (1 - open_top)
    wall = np.clip(ndimage.gaussian_filter(wall, 0.7), 0, 1).astype("f4")
    floor = np.clip(floor - wall, 0, 1)
    return wall, floor, entry_x, exit_x, pw


def flood(L, floor, entry_x, exit_x, pw):
    """Remplissage hydrostatique (case libre la plus basse d'abord) : volume d'eau
    nécessaire avant que l'eau n'atteigne la sortie."""
    fine = floor[:GH * FS, :GW * FS].reshape(GH, FS, GW, FS).mean((1, 3)) > 0.55
    sy = L.tank[3] // FS + 2
    hq = []; seq = 0; push = set()
    for gx in range(int((entry_x - pw / 2) // FS) + 1, int((entry_x + pw / 2) // FS)):
        if fine[sy, gx]:
            hq.append((-sy, seq, sy, gx)); seq += 1; push.add((sy, gx))
    heapq.heapify(hq)
    ey = int((L.Y1 + 20) // FS)
    n = 0
    while hq:
        _, _, y, x = heapq.heappop(hq)
        n += 1
        if y >= ey:
            break
        for dy, dx in ((1, 0), (0, 1), (0, -1), (-1, 0)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < GH and 0 <= nx < GW and ny >= sy and fine[ny, nx] and (ny, nx) not in push:
                push.add((ny, nx)); heapq.heappush(hq, (-ny, seq, ny, nx)); seq += 1
    maze_cells = fine[L.Y0 // FS:L.Y1 // FS].sum()
    return n * FS * FS, n / maze_cells


# ------------------------------------------------------------------ fluide (SPH)
class Fluid:
    """Relaxation double densité (Clavet 2005), unités : px et pas de temps."""
    h = 18.0
    k, kn = 0.12, 0.25
    sub = 360 // FPS             # sous-pas par image (360 pas/s)

    def __init__(self, floor, pipe, rate, drain_y, g=1500.0):
        from scipy.spatial import cKDTree
        self.KD = cKDTree
        s = self.h / 2.4
        self.s = s
        pts = np.array([(i * s + (j % 2) * s / 2, j * s * 0.866) for i in range(-6, 7) for j in range(-8, 9)])
        r = np.hypot(*pts.T); r = r[(r > 0) & (r < self.h)]
        self.rho0 = ((1 - r / self.h) ** 2).sum()
        self.area = s * s * 0.866
        inside = floor > 0.5
        sdf = ndimage.distance_transform_edt(inside) - ndimage.distance_transform_edt(~inside)
        sdf = ndimage.gaussian_filter(sdf.astype("f4"), 1.0)
        self.sdf = sdf
        self.gy, self.gx = np.gradient(sdf)
        self.dt = 1.0 / (FPS * self.sub)
        self.g = g * self.dt ** 2
        self.vmax = 1400 * self.dt
        self.x = np.zeros((0, 2)); self.v = np.zeros((0, 2))
        self.press = np.zeros(0)       # pression lissée par particule
        self.speed = np.zeros(0)
        self.pipe = pipe
        self.rate = rate
        self.acc = 0.0
        self.emitting = True
        self.emitted = 0
        self.drained = 0
        self.drain_y = drain_y

    def emit(self):
        x1, x2, y = self.pipe
        self.acc += self.rate * self.dt
        nrow = max(int((x2 - x1) / self.s), 1)
        if self.acc < nrow or not self.emitting:
            return
        if len(self.x):
            near = (self.x[:, 1] < y + self.s * 0.9) & (self.x[:, 0] > x1 - 4) & (self.x[:, 0] < x2 + 4)
            if near.any():           # le tuyau est plein jusqu'à la source
                return
        self.acc -= nrow
        xs = np.linspace(x1, x2, nrow) + np.random.uniform(-0.6, 0.6, nrow)
        nx = np.c_[xs, np.full(nrow, y) + np.random.uniform(-0.5, 0.5, nrow)]
        nv = np.c_[np.zeros(nrow), np.full(nrow, 550 * self.dt)]
        self.x = np.vstack([self.x, nx]); self.v = np.vstack([self.v, nv])
        self.press = np.concatenate([self.press, np.zeros(nrow)])
        self.emitted += nrow

    def step(self):
        self.emit()
        keep = self.x[:, 1] < self.drain_y if len(self.x) else None
        if keep is not None and not keep.all():       # la bonde évacue l'eau
            self.drained += int((~keep).sum())
            self.x, self.v, self.press = self.x[keep], self.v[keep], self.press[keep]
        x, v = self.x, self.v
        n = len(x)
        if n == 0:
            self.speed = np.zeros(0); return
        v[:, 1] += self.g
        sp = np.hypot(v[:, 0], v[:, 1])
        f = np.minimum(1, self.vmax / (sp + 1e-9)); v *= f[:, None]
        xp = x.copy(); x += v
        h = self.h
        pr = self.KD(x).query_pairs(h, output_type="ndarray")
        if len(pr):
            i, j = pr[:, 0], pr[:, 1]
            d = x[j] - x[i]; r = np.hypot(d[:, 0], d[:, 1]) + 1e-6; q = 1 - r / h
            rho = np.bincount(i, q * q, n) + np.bincount(j, q * q, n)
            rn = np.bincount(i, q ** 3, n) + np.bincount(j, q ** 3, n)
            P = self.k * (rho - self.rho0); Pn = self.kn * rn
            D = np.minimum(((P[i] + P[j]) * q + (Pn[i] + Pn[j]) * q * q) * 0.5, 1.0)
            dv = (v[j] - v[i]); u = (dv * d).sum(1) / r
            I = np.where(u < 0, 0.08 * q * u, 0.0) * 0.5
            dd = d / r[:, None] * D[:, None] * 0.5
            x[:, 0] += np.bincount(j, dd[:, 0], n) - np.bincount(i, dd[:, 0], n)
            x[:, 1] += np.bincount(j, dd[:, 1], n) - np.bincount(i, dd[:, 1], n)
            iv = d / r[:, None] * I[:, None]
            x[:, 0] += np.bincount(i, iv[:, 0], n) - np.bincount(j, iv[:, 0], n)
            x[:, 1] += np.bincount(i, iv[:, 1], n) - np.bincount(j, iv[:, 1], n)
            self.press += 0.02 * (np.maximum(rho - self.rho0, 0) - self.press)
        rad = 3.0
        xi = np.clip(x[:, 0].astype(int), 0, W - 1); yi = np.clip(x[:, 1].astype(int), 0, H - 1)
        s = self.sdf[yi, xi]
        hit = s < rad
        if hit.any():
            gx, gy = self.gx[yi[hit], xi[hit]], self.gy[yi[hit], xi[hit]]
            gn = np.hypot(gx, gy) + 1e-6
            push = (rad - s[hit])
            x[hit, 0] += gx / gn * push; x[hit, 1] += gy / gn * push
        nv = x - xp
        nv[hit] *= 0.97
        self.v = nv
        self.speed = np.hypot(nv[:, 0], nv[:, 1]) / self.dt


# ------------------------------------------------------------------ rendu
def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def build_static(wall):
    yy, xx = np.mgrid[0:H, 0:W].astype("f4")
    vig = 1 - 0.35 * (((xx - W / 2) / W) ** 2 + ((yy - H * 0.45) / H) ** 2) * 2.2
    base = np.array([0.045, 0.050, 0.062], "f4")
    bg = base[None, None, :] * vig[..., None]
    sh = ndimage.gaussian_filter(np.roll(np.roll(wall, 7, 0), 4, 1), 5)
    bg *= (1 - 0.55 * sh)[..., None]
    hb = ndimage.gaussian_filter(wall, 2.2)
    gy, gx = np.gradient(hb)
    lit = np.clip(0.55 - 9.0 * (gx * 0.55 + gy * 0.85), 0.15, 1.3)
    wcol = np.array([0.17, 0.185, 0.215], "f4")[None, None, :] * lit[..., None]
    return bg, wall[..., None], wcol


def make_cfg(seed):
    rng = random.Random(seed * 7919 + 17)
    return dict(seed=seed, target=rng.uniform(46.0, 50.0))


def solve(seed):
    """Choisit un labyrinthe où l'eau doit remplir ~45-65 % des couloirs avant de sortir."""
    cfg = make_cfg(seed)
    L = Layout()
    best = None
    for k in range(30):
        rng = random.Random(seed * 1000 + k)
        M = make_corridors(rng, L)
        wall, floor, entry_x, exit_x, pw = draw_geometry(L, M)
        vol, frac = flood(L, floor, entry_x, exit_x, pw)
        sc = abs(frac - 0.58)
        if best is None or sc < best[0]:
            best = (sc, (cfg, L, M, wall, floor, entry_x, exit_x, pw, vol, frac))
        if sc < 0.05:
            break
    return best[1]


CHORDS = [[220.0, 261.63, 329.63, 392.0], [174.61, 220.0, 261.63, 329.63],
          [130.81, 261.63, 329.63, 392.0], [196.0, 246.94, 293.66, 392.0]]


def generate(seed, out_path, fast=False):
    """fast=True : aperçu rapide en 540x960 (même physique, rendu 4x moins cher)."""
    R = 2 if fast else 1
    OW, OH = W // R, H // R
    np.random.seed(seed)
    cfg, L, M, wall, floor, entry_x, exit_x, pw, vol, frac = solve(seed)
    bg, wa, wcol = build_static(wall)
    tx1, ty1, tx2, ty2 = L.tank
    pipe = (entry_x - pw / 2 + 4, entry_x + pw / 2 - 4, ty2 + 10)
    s_ = Fluid.h / 2.4
    n_need = vol / (s_ * s_ * 0.866) * 1.7   # mesuré : ~1,7x le volume hydrostatique
    fl = Fluid(floor, pipe, rate=n_need / cfg["target"], drain_y=L.pool[3] + 40)
    base_rate = fl.rate
    t0 = 1.0
    y_lo, y_hi = 180, L.pool[3] + 20
    exit_y = L.Y1 + 20

    title = text_layer([("Watch The Water", F(FONT_BOLD, 70), TXT, 70),
                        ("Find Its Way Out", F(FONT_BOLD, 70), (110, 190, 250), 148)])
    title = (title[0][::R, ::R], title[1][::R, ::R])
    yy, xx = np.mgrid[y_lo:y_hi:R, 0:W:R].astype("f4")
    tank_in = ((xx > tx1 + WALL / 2) & (xx < tx2 - WALL / 2) & (yy < ty2 - WALL / 2) & (yy > ty1 - 20)).astype("f4")
    flo = floor[y_lo:y_hi:R, ::R]
    bgc, wac, wcc = bg[y_lo:y_hi:R, ::R], wa[y_lo:y_hi:R, ::R], wcol[y_lo:y_hi:R, ::R]
    # couleurs : basse pression = bleu clair, haute pression = bleu profond / indigo
    lowp = np.array([0.20, 0.64, 1.0], "f4"); highp = np.array([0.03, 0.17, 0.62], "f4")
    light = np.array([0.75, 0.93, 1.0], "f4")
    P_REF = 0.45
    full_bg = (np.clip(bg * (1 - wa) + wcol * wa, 0, 1) * 255).astype(np.uint8)[::R, ::R]

    tmp = tempfile.mkdtemp()
    vid, wav = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{OW}x{OH}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "20", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    HS = 2
    gw, gh = W // HS, H // HS
    ys, ye = y_lo // HS, y_hi // HS
    nrow = yy.shape[0]
    up = lambda a: np.array(Image.fromarray(a).resize((OW, (ye - ys) * HS // R), Image.BILINEAR))[:nrow]
    t_exit = None; f = 0; flow_log = []
    speed = 1.0                          # accéléré (time-lapse) si l'eau est en retard sur le planning
    while True:
        t = f / FPS
        tf = max(t - t0, 0)
        if t >= t0:
            want = 1.0
            if t_exit is None and tf > 0.8 * cfg["target"]:
                want = float(min(1.0 + (tf - 0.8 * cfg["target"]) / (0.07 * cfg["target"]), 5.0))
            speed += 0.04 * (want - speed)
            for _ in range(int(round(fl.sub * speed))):
                fl.step()
        x = fl.x
        if t_exit is None and len(x):
            m = (x[:, 1] > exit_y) & (np.abs(x[:, 0] - exit_x) < pw)
            if m.any():
                t_exit = tf
        if t_exit is not None and tf > t_exit + 1.5:
            fl.emitting = False          # le réservoir se ferme : le dédale se vide par la sortie
        if t_exit is None and tf > cfg["target"]:   # en retard : la source pousse un peu plus
            fl.rate = min(fl.rate * (1 + 0.4 / FPS), base_rate * 3)
        flow_log.append(float(np.mean(fl.speed)) if len(x) else 0.0)
        frame = full_bg.copy()
        if len(x):
            xi = np.clip((x[:, 0] / HS).astype(int), 0, gw - 1); yi = np.clip((x[:, 1] / HS).astype(int), 0, gh - 1)
            idx = yi * gw + xi
            dens = np.bincount(idx, minlength=gw * gh).reshape(gh, gw)[ys:ye].astype("f4")
            spd = np.bincount(idx, fl.speed, minlength=gw * gh).reshape(gh, gw)[ys:ye].astype("f4")
            prs = np.bincount(idx, fl.press, minlength=gw * gh).reshape(gh, gw)[ys:ye].astype("f4")
            d = ndimage.gaussian_filter(dens, 2.2)
            dw_ = ndimage.gaussian_filter(dens, 4.0) + 1e-3
            sv = ndimage.gaussian_filter(spd, 4.0) / dw_
            pv = ndimage.gaussian_filter(prs, 4.0) / dw_
            D_, S_, P_ = up(d), up(sv), up(pv)
            rest = HS * HS / fl.area
            A = smooth(0.30 * rest, 0.55 * rest, D_) * smooth(0.0, 0.5, flo + 0.15)
            rim = smooth(0.85, 0.35, D_ / rest)
        else:
            A = np.zeros(yy.shape, "f4"); S_ = P_ = rim = A
        if fl.emitting:
            lvl = ty1 + (ty2 - ty1) * (0.06 + 0.8 * min(fl.emitted / max(n_need * 1.6, 1), 1))
        At = tank_in * smooth(lvl - 1.5, lvl + 1.5, yy)
        foam = smooth(300, 1000, S_)
        pr = smooth(0.0, P_REF, P_)
        col = lowp + (highp - lowp) * pr[..., None]
        col = col + (light - col) * np.clip(0.5 * rim + 0.6 * foam, 0, 0.85)[..., None]
        shim = 0.05 * np.sin(xx * 0.05 + yy * 0.035 - t * 3.0) * np.sin(yy * 0.02 + xx * 0.01 - t * 1.9)
        col = col * (1 + shim[..., None])
        tcol = lowp + (highp - lowp) * (0.3 * smooth(lvl, ty2, yy))[..., None]
        col = np.where(At[..., None] > A[..., None], tcol, col)
        A = np.maximum(A, At)
        reg = bgc * (1 - A[..., None]) + col * A[..., None]
        reg = reg * (1 - wac) + wcc * wac
        frame[y_lo // R:y_lo // R + nrow] = (np.clip(reg, 0, 1) * 255).astype(np.uint8)
        blend(frame, title, 50 // R, 250 // R)
        p.stdin.write(frame.tobytes())
        f += 1
        if t_exit is not None:
            inside = ((x[:, 1] > L.Y0) & (x[:, 1] < L.Y1)).sum() if len(x) else 0
            if tf > t_exit + 8 or (tf > t_exit + 6 and flow_log[-1] < 25):
                break
        if tf > 150:                      # garde-fou absolu
            break
    p.stdin.close(); p.wait()
    t_end = f / FPS

    # ---- audio : eau réaliste (suit le débit) + nappe musicale douce
    au = Audio(t_end)
    fl_arr = np.array(flow_log)
    nsamp = int(t_end * SR)
    rngn = np.random.default_rng(seed)
    nz = rngn.normal(0, 1, nsamp).astype("f4")
    lo = np.convolve(nz, np.ones(60) / 60, "same") * math.sqrt(60)          # grondement
    hi = nz - np.convolve(nz, np.ones(6) / 6, "same")                         # ruissellement
    env = np.interp(np.arange(nsamp) / SR, np.arange(len(fl_arr)) / FPS, np.clip(fl_arr / 250, 0, 1))
    env = np.convolve(env, np.ones(2000) / 2000, "same")
    au.buf[:nsamp] += (0.10 * lo + 0.035 * hi) * env
    # gouttes / bulles aléatoires quand ça coule
    ar = random.Random(seed)
    tt = 0.5
    while tt < t_end - 0.5:
        e = env[min(int(tt * SR), nsamp - 1)]
        if e > 0.05 and ar.random() < 0.7:
            f0 = ar.uniform(500, 1100); L_ = 0.06
            ts = np.arange(int(L_ * SR)) / SR
            wv = np.sin(2 * np.pi * (f0 * ts + 900 * ts * ts)) * np.exp(-ts * 60) * 0.05 * e
            st = int(tt * SR); au.buf[st:st + len(wv)] += wv[:len(au.buf) - st]
        tt += ar.uniform(0.08, 0.35)
    # nappe : accords lents
    ct = 0.0; ci = 0
    while ct < t_end:
        for fq in CHORDS[ci % len(CHORDS)]:
            n_ = int(5.5 * SR); st = int(ct * SR)
            ts = np.arange(n_) / SR
            envp = np.minimum(1, ts / 1.5) * np.minimum(1, np.maximum(0, (5.5 - ts) / 1.8))
            wv = (np.sin(2 * np.pi * fq * ts) + 0.5 * np.sin(2 * np.pi * fq * 1.003 * ts) + 0.15 * np.sin(4 * np.pi * fq * ts)) * envp * 0.022
            e_ = min(n_, len(au.buf) - st)
            if e_ > 0: au.buf[st:st + e_] += wv[:e_]
        ct += 4.0; ci += 1
    if t_exit is not None:
        for kk, fq in enumerate([523.25, 659.25, 783.99, 1046.5]):
            au.tone(t0 + t_exit + 0.1 + 0.08 * kk, fq, 1.8, 0.10, 2.0)
    out = au.buf[:nsamp]
    out = out / (np.max(np.abs(out)) or 1) * 0.85
    au.buf[:nsamp] = out
    au.save(wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-shortest", out_path], check=True)
    info = dict(game="maze", seed=seed, result="escaped" if t_exit is not None else "stuck",
                exit_time=round(t_exit, 2) if t_exit is not None else None, fill_frac=round(float(frac), 2),
                particles=int(fl.emitted), duration=round(t_end, 2))
    with open(os.path.splitext(out_path)[0] + ".json", "w") as fh:
        json.dump(info, fh, indent=2)
    return info


def preview(seed, path):
    """Image fixe du dédale (sans eau), pour vérifier la géométrie rapidement."""
    cfg, L, M, wall, floor, entry_x, exit_x, pw, vol, frac = solve(seed)
    bg, wa, wcol = build_static(wall)
    img = np.clip(bg * (1 - wa) + wcol * wa, 0, 1)
    img[..., 2] += 0.08 * (floor > 0.5)
    Image.fromarray((np.clip(img, 0, 1) * 255).astype(np.uint8)).resize((540, 960)).save(path)
    return dict(frac=round(float(frac), 2), vol=vol)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="maze.mp4")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--fast", action="store_true", help="aperçu rapide 540x960")
    a = ap.parse_args()
    print(preview(a.seed, a.out) if a.preview else generate(a.seed, a.out, a.fast))
