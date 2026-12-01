#!/usr/bin/env python3
"""
Jeu « maze » : de l'eau coule d'un réservoir dans un labyrinthe vertical à une seule sortie.
« Will the water find the way out? » + chrono.

Le fluide est une vraie simulation de particules (SPH, relaxation double densité de
Clavet et al. 2005) : gravité, inertie, éclaboussures, et pression — l'eau remplit les
culs-de-sac et remonte dans les branches jusqu'à trouver le chemin de la sortie.
Les murs sont un champ de distance signée. Rendu « metaballs » lissé.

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
W, H, FPS, SR = 1080, 1920, 60, 44100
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

# ------------------------------------------------------------------ géométrie
SHAPES = ["rect", "hourglass", "vase", "barrel"]


def shape_mask(kind, cols, rows):
    m = np.zeros((rows, cols), bool)
    for j in range(rows):
        v = j / (rows - 1)
        if kind == "rect":
            hw = 1.0
        elif kind == "hourglass":
            hw = 1.0 - 0.62 * (1 - abs(2 * v - 1)) ** 1.3
        elif kind == "vase":
            hw = 0.45 + 0.55 * v ** 0.8
        else:  # barrel
            hw = 0.62 + 0.38 * math.sin(math.pi * v)
        for i in range(cols):
            u = (i + 0.5) / cols * 2 - 1
            m[j, i] = abs(u) <= hw + 0.5 / cols
    return m


def make_maze(rng, cols, rows, kind):
    act = shape_mask(kind, cols, rows)
    cells = [(i, j) for j in range(rows) for i in range(cols) if act[j, i]]
    start = (cols // 2, 0)
    seen = {start}; stack = [start]; pas = set()
    while stack:
        i, j = stack[-1]
        nb = [(i + di, j + dj) for di, dj in ((1, 0), (-1, 0), (0, 1), (0, -1))
              if 0 <= i + di < cols and 0 <= j + dj < rows and act[j + dj, i + di] and (i + di, j + dj) not in seen]
        if not nb:
            stack.pop(); continue
        n = rng.choice(nb)
        pas.add(frozenset(((i, j), n))); seen.add(n); stack.append(n)
    for (i, j) in cells:     # quelques boucles
        for n in ((i + 1, j), (i, j + 1)):
            if n[0] < cols and n[1] < rows and act[n[1], n[0]] and rng.random() < 0.05:
                pas.add(frozenset(((i, j), n)))
    bottom = [i for i in range(cols) if act[rows - 1, i]]
    exit_col = rng.choice(bottom[1:-1])
    return act, pas, start, exit_col


class Layout:
    def __init__(self, cols, rows, C):
        self.cols, self.rows, self.C = cols, rows, C
        self.x0 = (W - cols * C) // 2
        self.y0 = 400
        self.yb = self.y0 + rows * C
        self.tank = (W // 2 - 150, 250, W // 2 + 150, 360)   # intérieur du réservoir
        self.stub = 40
        self.pool = (self.x0, self.yb + self.stub, self.x0 + cols * C, self.yb + self.stub + 120)

    def cx(self, i):
        return self.x0 + i * self.C


def draw_geometry(L, act, pas, start, exit_col, ss=2):
    """Masques plein écran : murs (anti-aliasé) et sol (où l'eau peut aller)."""
    C, x0, y0 = L.C, L.x0, L.y0
    wall = Image.new("L", (W * ss, H * ss), 0)
    floor = Image.new("L", (W * ss, H * ss), 0)
    dw, df = ImageDraw.Draw(wall), ImageDraw.Draw(floor)
    r = WALL * ss / 2

    def seg(a, b):
        (ax, ay), (bx, by) = a, b
        dw.line([(ax * ss, ay * ss), (bx * ss, by * ss)], fill=255, width=int(WALL * ss))
        for (px, py) in (a, b):
            dw.ellipse([px * ss - r, py * ss - r, px * ss + r, py * ss + r], fill=255)

    def rect(x1, y1, x2, y2):
        df.rectangle([x1 * ss, y1 * ss, x2 * ss, y2 * ss], fill=255)

    rows, cols = act.shape
    for j in range(rows):
        for i in range(cols):
            if not act[j, i]:
                continue
            x, y = x0 + i * C, y0 + j * C
            rect(x, y, x + C, y + C)
            for (di, dj, a, b) in ((1, 0, (x + C, y), (x + C, y + C)), (-1, 0, (x, y), (x, y + C)),
                                   (0, 1, (x, y + C), (x + C, y + C)), (0, -1, (x, y), (x + C, y))):
                n = (i + di, j + dj)
                inside = 0 <= n[0] < cols and 0 <= n[1] < rows and act[n[1], n[0]]
                if inside and frozenset(((i, j), n)) in pas:
                    continue
                if not inside and dj == -1 and (i, j) == start:
                    continue
                if not inside and dj == 1 and j == rows - 1 and i == exit_col:
                    continue
                seg(a, b)
    tx1, ty1, tx2, ty2 = L.tank
    ex = L.cx(start[0])
    rect(ex, ty2, ex + C, y0)
    seg((ex, ty2), (ex, y0)); seg((ex + C, ty2), (ex + C, y0))
    seg((tx1, ty1 - 20), (tx1, ty2)); seg((tx2, ty1 - 20), (tx2, ty2))
    seg((tx1, ty2), (ex, ty2)); seg((ex + C, ty2), (tx2, ty2))
    # sortie + bassin de réception
    x = L.cx(exit_col)
    rect(x, L.yb, x + C, L.yb + L.stub)
    seg((x, L.yb), (x, L.yb + L.stub)); seg((x + C, L.yb), (x + C, L.yb + L.stub))
    px1, py1, px2, py2 = L.pool
    rect(px1, py1, px2, py2)
    seg((px1, py1), (px1, py2)); seg((px1, py2), (px2, py2)); seg((px2, py2), (px2, py1))
    seg((px1, py1), (x, py1)); seg((x + C, py1), (px2, py1))
    wall = np.array(wall.resize((W, H), Image.LANCZOS)).astype("f4") / 255
    floor = np.array(floor.resize((W, H), Image.BILINEAR)).astype("f4") / 255
    floor = np.clip(floor - wall, 0, 1)
    return wall, floor


def flood(L, floor, start, exit_col):
    """Remplissage hydrostatique (case libre la plus basse d'abord) : sert à estimer
    quel volume d'eau il faut avant d'atteindre la sortie."""
    fine = floor[:GH * FS, :GW * FS].reshape(GH, FS, GW, FS).mean((1, 3)) > 0.55
    ex = L.cx(start[0])
    sy = L.tank[3] // FS + 1
    hq = []; seq = 0; push = set()
    for gx in range(int(ex // FS) + 1, int((ex + L.C) // FS)):
        if fine[sy, gx]:
            hq.append((-sy, seq, sy, gx)); seq += 1; push.add((sy, gx))
    heapq.heapify(hq)
    yb = int((L.yb + L.stub // 2) // FS)
    n = 0
    while hq:
        _, _, y, x = heapq.heappop(hq)
        n += 1
        if y >= yb:
            break
        for dy, dx in ((1, 0), (0, 1), (0, -1), (-1, 0)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < GH and 0 <= nx < GW and ny >= sy and fine[ny, nx] and (ny, nx) not in push:
                push.add((ny, nx)); heapq.heappush(hq, (-ny, seq, ny, nx)); seq += 1
    maze_cells = fine[L.y0 // FS:L.yb // FS].sum()
    return n * FS * FS, n / maze_cells


# ------------------------------------------------------------------ fluide (SPH)
class Fluid:
    """Relaxation double densité (Clavet 2005), unités : px et pas de temps."""
    h = 15.0
    k, kn = 0.12, 0.25
    sub = 6                      # sous-pas par image (360 pas/s)

    def __init__(self, floor, pipe, rate, g=1500.0):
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
        self.pipe = pipe            # (x1, x2, y)
        self.rate = rate            # particules / s
        self.acc = 0.0
        self.emitting = True
        self.emitted = 0
        self.speed = np.zeros(0)

    def emit(self):
        x1, x2, y = self.pipe
        self.acc += self.rate * self.dt
        nrow = max(int((x2 - x1) / self.s), 1)
        if self.acc < nrow or not self.emitting:
            return
        if len(self.x):
            near = (self.x[:, 1] < y + self.s * 1.2) & (self.x[:, 0] > x1 - 4) & (self.x[:, 0] < x2 + 4)
            if near.any():           # tube plein : l'eau est remontée jusqu'à la source
                return
        self.acc -= nrow
        xs = np.linspace(x1, x2, nrow) + np.random.uniform(-0.6, 0.6, nrow)
        nx = np.c_[xs, np.full(nrow, y) + np.random.uniform(-0.5, 0.5, nrow)]
        nv = np.c_[np.zeros(nrow), np.full(nrow, 260 * self.dt)]
        self.x = np.vstack([self.x, nx]); self.v = np.vstack([self.v, nv])
        self.emitted += nrow

    def step(self):
        self.emit()
        x, v = self.x, self.v
        n = len(x)
        if n == 0:
            return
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
            # viscosité légère (le long des paires) pour un écoulement plus « liquide »
            dv = (v[j] - v[i]); u = (dv * d).sum(1) / r
            I = np.where(u < 0, 0.08 * q * u, 0.0) * 0.5
            dd = d / r[:, None] * D[:, None] * 0.5
            x[:, 0] += np.bincount(j, dd[:, 0], n) - np.bincount(i, dd[:, 0], n)
            x[:, 1] += np.bincount(j, dd[:, 1], n) - np.bincount(i, dd[:, 1], n)
            iv = d / r[:, None] * I[:, None]
            x[:, 0] += np.bincount(i, iv[:, 0], n) - np.bincount(j, iv[:, 0], n)
            x[:, 1] += np.bincount(i, iv[:, 1], n) - np.bincount(j, iv[:, 1], n)
        # murs : champ de distance signée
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
        # un peu de frottement contre les parois
        nv[hit] *= 0.97
        self.v = nv
        self.speed = np.hypot(nv[:, 0], nv[:, 1]) / self.dt


# ------------------------------------------------------------------ rendu
def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def build_static(wall, floor):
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
    return dict(seed=seed, shape=rng.choice(SHAPES), cols=13, rows=17, C=60,
                target=rng.uniform(19.0, 24.0))


def solve(seed):
    """Choisit un labyrinthe où l'eau doit remplir ~40-60 % du dédale avant de sortir."""
    cfg = make_cfg(seed)
    L = Layout(cfg["cols"], cfg["rows"], cfg["C"])
    best = None
    for k in range(30):
        rng = random.Random(seed * 1000 + k)
        act, pas, start, exit_col = make_maze(rng, cfg["cols"], cfg["rows"], cfg["shape"])
        wall, floor = draw_geometry(L, act, pas, start, exit_col)
        vol, frac = flood(L, floor, start, exit_col)
        sc = abs(frac - 0.38)
        if best is None or sc < best[0]:
            best = (sc, (cfg, L, act, start, exit_col, wall, floor, vol, frac))
        if sc < 0.05:
            break
    return best[1]


def fmt_time(t):
    return f"{int(t // 60):02d}:{t % 60:05.2f}"


def generate(seed, out_path):
    np.random.seed(seed)
    cfg, L, act, start, exit_col, wall, floor, vol, frac = solve(seed)
    bg, wa, wcol = build_static(wall, floor)
    tx1, ty1, tx2, ty2 = L.tank
    ex = L.cx(start[0])
    pipe = (ex + WALL / 2 + 4, ex + L.C - WALL / 2 - 4, ty2 + 8)
    n_need = vol / (Fluid.h / 2.4) ** 2 / 0.866 * 1.25   # la colonne d'eau se tasse un peu
    fl = Fluid(floor, pipe, rate=n_need / cfg["target"] * 1.05)
    t0 = 0.8
    y_lo, y_hi = 180, L.pool[3] + 14
    exit_y = L.yb + L.stub * 0.5
    ex_x1, ex_x2 = L.cx(exit_col), L.cx(exit_col) + L.C

    title = text_layer([("Will The Water Find", F(FONT_BOLD, 70), TXT, 70),
                        ("The Way Out?", F(FONT_BOLD, 70), (110, 190, 250), 148)])
    hud_y = L.pool[3] + 30
    yy, xx = np.mgrid[y_lo:y_hi, 0:W].astype("f4")
    tank_in = ((xx > tx1 + WALL / 2) & (xx < tx2 - WALL / 2) & (yy < ty2 - WALL / 2) & (yy > ty1 - 20)).astype("f4")
    flo = floor[y_lo:y_hi]
    bgc, wac, wcc = bg[y_lo:y_hi], wa[y_lo:y_hi], wcol[y_lo:y_hi]
    deep = np.array([0.04, 0.33, 0.80], "f4"); mid = np.array([0.15, 0.58, 0.98], "f4")
    light = np.array([0.70, 0.92, 1.0], "f4")
    full_bg = (np.clip(bg * (1 - wa) + wcol * wa, 0, 1) * 255).astype(np.uint8)

    tmp = tempfile.mkdtemp()
    vid, wav = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "19", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    HS = 2                          # rendu du champ à demi-résolution
    gw, gh = W // HS, H // HS
    t_exit = None; f = 0; flow_log = []
    t_cap = t0 + cfg["target"] * 2.0
    while True:
        t = f / FPS
        if t >= t0:
            for _ in range(fl.sub):
                fl.step()
        tf = max(t - t0, 0)
        x = fl.x
        if t_exit is None and len(x):
            m = (x[:, 1] > exit_y) & (x[:, 0] > ex_x1) & (x[:, 0] < ex_x2)
            if m.any():
                t_exit = tf
        if t_exit is not None and tf > t_exit + 2.5:
            fl.emitting = False
        if t_exit is None and tf > cfg["target"] + 3:   # en retard : la source pousse plus fort
            fl.rate = min(fl.rate * (1 + 0.6 / FPS), n_need / cfg["target"] * 3)
        flow_log.append(float(np.mean(fl.speed)) if len(x) else 0.0)
        # ---- champ « metaballs »
        frame = full_bg.copy()
        if len(x):
            xi = np.clip((x[:, 0] / HS).astype(int), 0, gw - 1); yi = np.clip((x[:, 1] / HS).astype(int), 0, gh - 1)
            idx = yi * gw + xi
            dens = np.bincount(idx, minlength=gw * gh).reshape(gh, gw).astype("f4")
            spd = np.bincount(idx, fl.speed, minlength=gw * gh).reshape(gh, gw).astype("f4")
            ys, ye = y_lo // HS, y_hi // HS
            d = ndimage.gaussian_filter(dens[ys:ye], 1.7)
            sv = ndimage.gaussian_filter(spd[ys:ye], 2.5) / (ndimage.gaussian_filter(dens[ys:ye], 2.5) + 1e-3)
            core = ndimage.gaussian_filter(dens[ys:ye], 5.0)
            up = lambda a: np.array(Image.fromarray(a).resize((W, (ye - ys) * HS), Image.BILINEAR))[:y_hi - y_lo]
            D_, S_, K_ = up(d), up(sv), up(core)
            rest = HS * HS / fl.area
            A = smooth(0.30 * rest, 0.55 * rest, D_)
            A = A * smooth(0.0, 0.5, flo + 0.15)
        else:
            A = np.zeros((y_hi - y_lo, W), "f4"); S_ = A; K_ = A; rest = 1
        lvl = ty1 + (ty2 - ty1) * (0.08 + 0.75 * min(fl.emitted / max(n_need * 1.3, 1), 1))
        At = tank_in * smooth(lvl - 1.5, lvl + 1.5, yy)
        # ---- couleur : profondeur (centre plus dense = plus sombre), bord clair, écume rapide
        fill = np.clip(K_ / rest, 0, 1)
        rim = smooth(0.85, 0.35, D_ / rest) if len(x) else A
        foam = smooth(350, 1100, S_)
        col = mid + (deep - mid) * fill[..., None] * 0.75
        col = col + (light - col) * np.clip(0.55 * rim + 0.6 * foam, 0, 0.85)[..., None]
        shim = 0.05 * np.sin(xx * 0.05 + yy * 0.035 - t * 3.0) * np.sin(yy * 0.02 + xx * 0.01 - t * 1.9)
        col = col * (1 + shim[..., None])
        tcol = mid + (deep - mid) * smooth(lvl, ty2, yy)[..., None] * 0.8
        col = np.where(At[..., None] > A[..., None], tcol, col)
        A = np.maximum(A, At)
        reg = bgc * (1 - A[..., None]) + col * A[..., None]
        reg = reg * (1 - wac) + wcc * wac
        frame[y_lo:y_hi] = (np.clip(reg, 0, 1) * 255).astype(np.uint8)
        blend(frame, title, 50, 250)
        # ---- chrono
        tshow = tf if t_exit is None else t_exit
        found = t_exit is not None and tf > t_exit + 0.2
        hud = text_layer([(fmt_time(tshow), F(FONT_BOLD, 66), (110, 200, 255) if found else TXT, hud_y)])
        blend(frame, hud, hud_y - 10, hud_y + 100)
        if found:
            rv = text_layer([("It found the way out!", F(FONT_BOLD, 58), TXT, hud_y + 95)])
            blend(frame, rv, hud_y + 85, hud_y + 190)
        p.stdin.write(frame.tobytes())
        f += 1
        if t_exit is not None and tf > t_exit + 3.8:
            break
        if tf > t_cap:
            break
    p.stdin.close(); p.wait()
    t_end = f / FPS

    au = Audio(t_end)
    ar = random.Random(seed)
    # ruissellement dont le volume suit la vitesse moyenne du fluide
    fl_arr = np.array(flow_log)
    nz = np.random.default_rng(seed).normal(0, 1, int(t_end * SR)).astype("f4")
    k = 50; nz = np.convolve(nz, np.ones(k) / k, "same") * math.sqrt(k)
    env = np.interp(np.arange(len(nz)) / SR, np.arange(len(fl_arr)) / FPS, np.clip(fl_arr / 300, 0, 1))
    au.buf[:len(nz)] += nz * env * 0.12
    pent = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]
    tt = t0 + 0.4
    while tt < t0 + (t_exit if t_exit is not None else t_end):
        au.tone(tt, ar.choice(pent), 0.5, 0.08, 9, harm=0.05)
        tt += ar.uniform(0.4, 0.9)
    if t_exit is not None:
        for kk, fq in enumerate([523.25, 659.25, 783.99, 1046.5]):
            au.tone(t0 + t_exit + 0.2 + 0.07 * kk, fq, 1.6, 0.25, 2.5)
    au.save(wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-shortest", out_path], check=True)
    info = dict(game="maze", seed=seed, shape=cfg["shape"], result="escaped" if t_exit is not None else "stuck",
                exit_time=round(t_exit, 2) if t_exit is not None else None, fill_frac=round(float(frac), 2),
                particles=int(fl.emitted), duration=round(t_end, 2))
    with open(os.path.splitext(out_path)[0] + ".json", "w") as fh:
        json.dump(info, fh, indent=2)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="maze.mp4")
    a = ap.parse_args()
    print(generate(a.seed, a.out))
