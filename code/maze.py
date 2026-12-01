#!/usr/bin/env python3
"""
Jeu « maze » : de l'eau coule d'un réservoir dans un labyrinthe vertical.
Trois sorties en bas (A, B, C) — laquelle l'eau atteint-elle en premier ?

L'écoulement est une inondation pondérée par la gravité (Dijkstra sur une grille fine :
descendre est rapide, aller de côté plus lent, remonter très lent). Le temps d'arrivée
de l'eau en chaque point est calculé une fois, puis chaque image n'est qu'un seuil.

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
LETTERS = "ABC"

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
    # quelques boucles pour multiplier les chemins
    for (i, j) in cells:
        for n in ((i + 1, j), (i, j + 1)):
            if n[0] < cols and n[1] < rows and act[n[1], n[0]] and rng.random() < 0.07:
                pas.add(frozenset(((i, j), n)))
    bottom = [i for i in range(cols) if act[rows - 1, i]]
    k = len(bottom)
    picks = [bottom[int(round(f * (k - 1)))] for f in (rng.uniform(0.04, 0.2), rng.uniform(0.45, 0.55), rng.uniform(0.8, 0.96))]
    return act, pas, start, picks


class Layout:
    def __init__(self, cols, rows, C):
        self.cols, self.rows, self.C = cols, rows, C
        self.x0 = (W - cols * C) // 2
        self.y0 = 400
        self.yb = self.y0 + rows * C
        self.tank = (W // 2 - 150, 250, W // 2 + 150, 360)   # intérieur du réservoir
        self.stub = 42                                       # longueur des sorties
        self.basin_h = 105

    def cx(self, i):
        return self.x0 + i * self.C


def draw_geometry(L, act, pas, start, exits, ss=2):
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
                if not inside and dj == 1 and j == rows - 1 and i in exits:
                    continue
                seg(a, b)
    # entrée : tube depuis le réservoir
    tx1, ty1, tx2, ty2 = L.tank
    ex = L.cx(start[0])
    rect(ex, ty2, ex + C, y0)
    seg((ex, ty2), (ex, y0)); seg((ex + C, ty2), (ex + C, y0))
    rect(tx1, ty1, tx2, ty2)
    seg((tx1, ty1 - 20), (tx1, ty2)); seg((tx2, ty1 - 20), (tx2, ty2))
    seg((tx1, ty2), (ex, ty2)); seg((ex + C, ty2), (tx2, ty2))
    # sorties + bassins
    basins = []
    for i in exits:
        x = L.cx(i)
        rect(x, L.yb, x + C, L.yb + L.stub)
        seg((x, L.yb), (x, L.yb + L.stub)); seg((x + C, L.yb), (x + C, L.yb + L.stub))
        bw = min(C * 1.7, C * 1.7)
        bx1, bx2 = x + C / 2 - bw / 2, x + C / 2 + bw / 2
        by1, by2 = L.yb + L.stub + 12, L.yb + L.stub + 12 + L.basin_h
        seg((bx1, by1), (bx1, by2)); seg((bx1, by2), (bx2, by2)); seg((bx2, by2), (bx2, by1))
        basins.append((bx1 + WALL / 2, by1, bx2 - WALL / 2, by2 - WALL / 2, x + WALL / 2, x + C - WALL / 2))
    wall = np.array(wall.resize((W, H), Image.LANCZOS)).astype("f4") / 255
    floor = np.array(floor.resize((W, H), Image.BILINEAR)).astype("f4") / 255
    floor = np.clip(floor - wall, 0, 1)
    return wall, floor, basins


def flood(L, floor, start, exits, rng):
    """Remplissage hydrostatique : l'eau occupe toujours la case libre la plus basse
    qu'elle peut atteindre. Elle tombe donc dans les descentes, remplit les culs-de-sac,
    et quand le chemin remonte, tout le bassin connecté monte au même niveau (pression)
    jusqu'à déborder — parfois jusqu'à remonter vers la source.
    Retourne l'ordre de remplissage (en cases) de chaque case fine."""
    fine = floor[:GH * FS, :GW * FS].reshape(GH, FS, GW, FS).mean((1, 3)) > 0.55
    INF = 1e9
    T = np.full((GH, GW), INF, "f8")
    ex = L.cx(start[0])
    sy = L.tank[3] // FS + 1
    hq = []; seq = 0; push = set()
    for gx in range(int(ex // FS) + 1, int((ex + L.C) // FS)):
        if fine[sy, gx]:
            hq.append((-sy, seq, sy, gx)); seq += 1; push.add((sy, gx))
    heapq.heapify(hq)
    n = 0
    while hq:
        _, _, y, x = heapq.heappop(hq)
        T[y, x] = n; n += 1
        for dy, dx in ((1, 0), (0, 1), (0, -1), (-1, 0)):
            ny, nx = y + dy, x + dx
            if 0 <= ny < GH and 0 <= nx < GW and ny >= sy and fine[ny, nx] and (ny, nx) not in push:
                push.add((ny, nx)); heapq.heappush(hq, (-ny, seq, ny, nx)); seq += 1
    yb = int((L.yb + L.stub) // FS) - 2
    arr = []
    for i in exits:
        xs = range(int(L.cx(i) // FS), int((L.cx(i) + L.C) // FS) + 1)
        arr.append(min(T[yb, x] for x in xs))
    maze_cells = fine[L.y0 // FS:L.yb // FS].sum()
    return T, arr, maze_cells


# ------------------------------------------------------------------ rendu
def smooth(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0, 1)
    return t * t * (3 - 2 * t)


def build_static(wall, floor, rng):
    yy, xx = np.mgrid[0:H, 0:W].astype("f4")
    # fond : gris-bleu très sombre avec léger vignettage
    vig = 1 - 0.35 * (((xx - W / 2) / W) ** 2 + ((yy - H * 0.45) / H) ** 2) * 2.2
    base = np.array([0.045, 0.050, 0.062], "f4")
    bg = base[None, None, :] * vig[..., None]
    # ombre portée des murs
    sh = ndimage.gaussian_filter(np.roll(np.roll(wall, 7, 0), 4, 1), 5)
    bg *= (1 - 0.55 * sh)[..., None]
    # murs en relief : éclairage depuis le haut-gauche
    hb = ndimage.gaussian_filter(wall, 2.2)
    gy, gx = np.gradient(hb)
    lit = np.clip(0.55 - 9.0 * (gx * 0.55 + gy * 0.85), 0.15, 1.3)
    wcol = np.array([0.17, 0.185, 0.215], "f4")[None, None, :] * lit[..., None]
    wcol += 0.06 * smooth(0.3, 0.0, gy * 6 + 0.15)[..., None] * 0
    # eau : couleur de base (centre des couloirs plus clair = volume)
    dist = ndimage.distance_transform_edt(floor > 0.5).astype("f4")
    depth = np.clip(dist / 20.0, 0, 1)
    deep = np.array([0.05, 0.36, 0.78], "f4"); light = np.array([0.30, 0.72, 0.98], "f4")
    wat = deep + (light - deep) * (depth ** 0.7)[..., None]
    return bg, wall[..., None], wcol, wat, dist


def make_cfg(seed):
    rng = random.Random(seed * 7919 + 17)
    return dict(seed=seed, shape=rng.choice(SHAPES), cols=13, rows=17, C=60,
                fill_time=rng.uniform(19.0, 23.0))


def solve(seed, want=None):
    """Cherche un labyrinthe où l'eau doit remplir une bonne partie du dédale avant de sortir."""
    cfg = make_cfg(seed)
    L = Layout(cfg["cols"], cfg["rows"], cfg["C"])
    best = None
    for k in range(40):
        rng = random.Random(seed * 1000 + k)
        act, pas, start, exits = make_maze(rng, cfg["cols"], cfg["rows"], cfg["shape"])
        if len(set(exits)) < 3 or min(np.diff(sorted(exits))) < 2:
            continue
        wall, floor, basins = draw_geometry(L, act, pas, start, exits)
        T, arr, nmaze = flood(L, floor, start, exits, None)
        order = np.argsort(arr)
        a1, a2 = arr[order[0]], arr[order[1]]
        if want is not None and LETTERS[order[0]] != want:
            continue
        frac = a1 / nmaze                       # part du labyrinthe remplie avant la sortie
        v = a1 / cfg["fill_time"]
        gap = (a2 - a1) / v
        if gap < 0.8:
            continue
        sc = abs(frac - 0.6)
        if best is None or sc < best[0]:
            best = (sc, (cfg, L, act, start, exits, wall, floor, basins, T, arr, int(order[0]), v))
        if sc < 0.12:
            break
    if best is None:
        raise RuntimeError("aucun labyrinthe satisfaisant")
    return best[1]


def generate(seed, out_path, want=None):
    cfg, L, act, start, exits, wall, floor, basins, T, arr, win, v = solve(seed, want)
    rng = np.random.default_rng(seed)
    bg, wa, wcol, wat, dist = build_static(wall, floor, rng)
    Dw = arr[win]
    tw = Dw / v                         # instant où l'eau atteint la sortie gagnante
    t0 = 1.0                            # petite intro avant que l'eau parte
    pour = 1.6
    t_end = t0 + tw + pour + 2.6
    y_lo, y_hi = 180, L.yb + L.stub + 12 + L.basin_h + 20
    Ti = np.where(T < 1e8, T, 1e6).astype("f4")

    title = text_layer([("Which Exit Does The", F(FONT_BOLD, 70), TXT, 70),
                        ("Water Reach First?", F(FONT_BOLD, 70), (110, 190, 250), 148)])
    lab_y = L.yb + L.stub + 12 + L.basin_h + 8
    labels = text_layer([(LETTERS[k], F(FONT_BOLD, 62), SUBTXT, lab_y, L.cx(i) + L.C / 2 - 20)
                         for k, i in enumerate(exits)])
    win_lab = text_layer([(LETTERS[win], F(FONT_BOLD, 62), (110, 200, 255), lab_y, L.cx(exits[win]) + L.C / 2 - 20)])
    reveal = text_layer([(f"Exit {LETTERS[win]}! Did you guess it?", F(FONT_BOLD, 64), TXT, lab_y + 95)])
    guess = text_layer([("comment your guess before it's over", F(FONT_SEMI, 34), SUBTXT, lab_y + 110)])

    yy, xx = np.mgrid[y_lo:y_hi, 0:W].astype("f4")
    tx1, ty1, tx2, ty2 = L.tank
    tank_in = ((xx > tx1 + WALL / 2) & (xx < tx2 - WALL / 2) & (yy < ty2 - WALL / 2) & (yy > ty1 - 20)).astype("f4")
    flo = floor[y_lo:y_hi]
    bgc, wac, wcc, watc = bg[y_lo:y_hi], wa[y_lo:y_hi], wcol[y_lo:y_hi], wat[y_lo:y_hi]
    edge = smooth(0.0, 3.0, dist[y_lo:y_hi])

    tmp = tempfile.mkdtemp()
    vid, wav = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                          "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                          "-crf", "19", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    full_bg = (np.clip(bg * (1 - wa) + wcol * wa, 0, 1) * 255).astype(np.uint8)
    n_frames = int(t_end * FPS)
    for f in range(n_frames):
        t = f / FPS
        tf = t - t0
        if tf < tw:
            D = max(tf, 0) * v
        else:  # l'eau s'écoule par la sortie : le reste ralentit et s'arrête
            D = Dw + v * 0.25 * (1 - math.exp(-(tf - tw) / 0.25))
        frame = full_bg.copy()
        a = np.clip((D - Ti) / (v * 2.0 / FPS) + 0.5, 0, 1)
        a = ndimage.maximum_filter(a, size=(5, 5))   # les filets d'eau ont une épaisseur
        A = np.array(Image.fromarray(a).resize((GW * FS, GH * FS), Image.BILINEAR))
        A = smooth(0.35, 0.65, A[y_lo:y_hi]) * flo
        # réservoir qui se vide
        lvl = ty1 + (ty2 - ty1) * (0.08 + 0.72 * min(max(tf, 0) / (tw + pour), 1))
        A = np.maximum(A, tank_in * smooth(lvl - 1.5, lvl + 1.5, yy))
        # bassin gagnant qui se remplit + filet d'eau
        bx1, by1, bx2, by2, sx1, sx2 = basins[win]
        if tf > tw:
            k = min((tf - tw) / pour, 1)
            blvl = by2 - (by2 - by1) * 0.62 * (k ** 0.8)
            m = (xx > bx1) & (xx < bx2) & (yy > blvl) & (yy < by2)
            cxs = (sx1 + sx2) / 2; hw = (sx2 - sx1) / 2 * (0.75 - 0.25 * k)
            st = (np.abs(xx - cxs) < hw) & (yy >= L.yb + L.stub - 4) & (yy <= blvl + 2)
            A = np.maximum(A, (m | st).astype("f4"))
        # couleur de l'eau : front plus clair (écume), reflets mouvants
        age = ndimage.maximum_filter(np.clip((D - Ti) / (v * 0.35), 0, 1), size=(5, 5))
        age = np.array(Image.fromarray(age).resize((GW * FS, GH * FS), Image.BILINEAR))[y_lo:y_hi]
        foam = (1 - age) ** 2 * A
        shim = 0.06 * np.sin(xx * 0.045 + yy * 0.03 - t * 3.1) * np.sin(yy * 0.021 - t * 1.7)
        col = watc * (0.88 + shim[..., None] + 0.12 * edge[..., None]) + 0.35 * foam[..., None]
        reg = bgc * (1 - A[..., None]) + col * A[..., None]
        reg = reg * (1 - wac) + wcc * wac
        frame[y_lo:y_hi] = (np.clip(reg, 0, 1) * 255).astype(np.uint8)
        blend(frame, title, 50, 250)
        blend(frame, labels, lab_y - 10, lab_y + 90)
        if tf > tw + 0.4:
            blend(frame, win_lab, lab_y - 10, lab_y + 90)
            blend(frame, reveal, lab_y + 80, lab_y + 200)
        else:
            blend(frame, guess, lab_y + 90, lab_y + 170)
        p.stdin.write(frame.tobytes())
    p.stdin.close(); p.wait()

    # audio : ruissellement doux + petites gouttes, carillon à l'arrivée
    au = Audio(t_end)
    ar = random.Random(seed)
    au.noise(t0, tw + pour, 0.10, 0.0, lp=60, seed=seed)
    tt = t0 + 0.3
    pent = [523.25, 587.33, 659.25, 783.99, 880.0, 1046.5]
    while tt < t0 + tw:
        au.tone(tt, ar.choice(pent), 0.5, 0.10, 9, harm=0.05)
        tt += ar.uniform(0.35, 0.8)
    for k, fq in enumerate([523.25, 659.25, 783.99, 1046.5]):
        au.tone(t0 + tw + 0.4 + 0.07 * k, fq, 1.6, 0.25, 2.5)
    au.save(wav)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "160k", "-shortest", out_path], check=True)
    info = dict(game="maze", seed=seed, shape=cfg["shape"], answer=LETTERS[win],
                arrivals=[round(x / v, 2) for x in arr], duration=round(t_end, 2))
    with open(os.path.splitext(out_path)[0] + ".json", "w") as fh:
        json.dump(info, fh, indent=2)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="maze.mp4")
    ap.add_argument("--want", choices=list(LETTERS))
    a = ap.parse_args()
    print(generate(a.seed, a.out, a.want))
