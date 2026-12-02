#!/usr/bin/env python3
"""
Jeu « quoridor » : deux bots s'affrontent au Quoridor (plateau 9x9).
Rouge part en haut et doit atteindre la ligne du bas, Bleu l'inverse.
À chaque tour : avancer d'une case OU poser un mur (bâton de 2 cases) pour rallonger
le chemin adverse. 10 murs chacun. Un mur ne peut jamais fermer complètement un chemin.

Rendu 2D (PIL), fond sonore + bruitage à chaque déplacement / pose de mur.

Usage :
  python3 code/quoridor.py --seed 3 --out q.mp4            # 1080x1920
  python3 code/quoridor.py --seed 3 --out q.mp4 --fast     # aperçu 540x960
"""
import argparse, json, math, os, random, subprocess, tempfile, wave
from collections import deque
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 44100
N = 9
_HERE = os.path.dirname(os.path.abspath(__file__))
def _font(p, name):
    return p if os.path.exists(p) else os.path.join(_HERE, "fonts", name)
FONT_BOLD = _font("/usr/share/fonts/opentype/inter/Inter-Bold.otf", "Inter-Bold.otf")
FONT_SEMI = _font("/usr/share/fonts/opentype/inter/Inter-SemiBold.otf", "Inter-SemiBold.otf")

# paires de couleurs (nom, couleur, couleur claire) — une paire par vidéo
PALETTES = [
    (("GOLD", (246, 186, 64), (255, 226, 150)), ("VIOLET", (150, 100, 245), (205, 182, 255))),
    (("CORAL", (255, 112, 96), (255, 182, 168)), ("MINT", (56, 214, 168), (160, 245, 215))),
    (("ORANGE", (255, 140, 40), (255, 200, 140)), ("CYAN", (40, 200, 240), (160, 235, 255))),
    (("PINK", (245, 92, 170), (255, 175, 215)), ("LIME", (150, 220, 60), (205, 245, 150))),
]
RED = (235, 72, 72); BLUE = (64, 128, 245)
RED_L = (255, 150, 140); BLUE_L = (140, 185, 255)


def set_palette(i):
    global RED, BLUE, RED_L, BLUE_L, NAMES
    (n0, c0, l0), (n1, c1, l1) = PALETTES[i % len(PALETTES)]
    RED, RED_L, BLUE, BLUE_L = c0, l0, c1, l1
    NAMES = (n0, n1)
NAMES = ("RED", "BLUE")


# ------------------------------------------------------------------ règles
class Game:
    def __init__(self):
        self.pos = [(0, N // 2), (N - 1, N // 2)]        # (ligne, colonne) : 0 = rouge, 1 = bleu
        self.goal = [N - 1, 0]
        self.walls_left = [10, 10]
        self.walls = []                                    # (orientation 'h'/'v', r, c)
        self.blocked = set()                               # arêtes bloquées frozenset((a,b))

    def edges_of(self, w):
        o, r, c = w
        if o == "h":   # entre les lignes r et r+1, colonnes c et c+1
            return [frozenset(((r, c), (r + 1, c))), frozenset(((r, c + 1), (r + 1, c + 1)))]
        return [frozenset(((r, c), (r, c + 1))), frozenset(((r + 1, c), (r + 1, c + 1)))]

    def can_place(self, w):
        o, r, c = w
        if not (0 <= r < N - 1 and 0 <= c < N - 1):
            return False
        for (o2, r2, c2) in self.walls:
            if (r2, c2) == (r, c):
                return False                                # même centre (croisement ou doublon)
            if o2 == o == "h" and r2 == r and abs(c2 - c) == 1:
                return False
            if o2 == o == "v" and c2 == c and abs(r2 - r) == 1:
                return False
        return True

    def open_(self, a, b, blocked=None):
        bl = self.blocked if blocked is None else blocked
        return 0 <= b[0] < N and 0 <= b[1] < N and frozenset((a, b)) not in bl

    def dist(self, p, blocked=None):
        """Plus court chemin (en cases) du joueur p jusqu'à sa ligne d'arrivée."""
        start = self.pos[p]; g = self.goal[p]
        seen = {start: 0}; q = deque([start])
        while q:
            u = q.popleft()
            if u[0] == g:
                return seen[u]
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                v = (u[0] + d[0], u[1] + d[1])
                if v not in seen and self.open_(u, v, blocked):
                    seen[v] = seen[u] + 1; q.append(v)
        return None

    def path(self, p):
        start = self.pos[p]; g = self.goal[p]
        par = {start: None}; q = deque([start])
        while q:
            u = q.popleft()
            if u[0] == g:
                out = []
                while u is not None:
                    out.append(u); u = par[u]
                return out[::-1]
            for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                v = (u[0] + d[0], u[1] + d[1])
                if v not in par and self.open_(u, v):
                    par[v] = u; q.append(v)
        return [start]

    def moves(self, p):
        """Déplacements légaux (avec saut par-dessus l'adversaire)."""
        me, op = self.pos[p], self.pos[1 - p]
        out = []
        for d in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            v = (me[0] + d[0], me[1] + d[1])
            if not self.open_(me, v):
                continue
            if v != op:
                out.append(v); continue
            j = (v[0] + d[0], v[1] + d[1])
            if self.open_(v, j):
                out.append(j)
            else:
                for e in ((d[1], d[0]), (-d[1], -d[0])):
                    k = (v[0] + e[0], v[1] + e[1])
                    if self.open_(v, k) and k != me:
                        out.append(k)
        return out

    def dist_from(self, p, cell):
        old = self.pos[p]; self.pos[p] = cell
        d = self.dist(p); self.pos[p] = old
        return d


class Bot:
    def __init__(self, rng, aggr):
        self.rng = rng; self.aggr = aggr

    def play(self, g, p):
        op = 1 - p
        my, od = g.dist(p), g.dist(op)
        best_w, best_s = None, -1e9
        if g.walls_left[p] > 0:
            cands = []
            for o in "hv":
                for r in range(N - 1):
                    for c in range(N - 1):
                        cands.append((o, r, c))
            for w in cands:
                if not g.can_place(w):
                    continue
                bl = g.blocked | set(g.edges_of(w))
                d_op, d_me = g.dist(op, bl), g.dist(p, bl)
                if d_op is None or d_me is None:
                    continue
                s = (d_op - od) - 1.2 * (d_me - my) + self.rng.uniform(0, 0.4)
                if s > best_s:
                    best_s, best_w = s, w
        # poser un mur s'il rallonge vraiment l'adversaire, surtout quand il est en avance
        # bots économes : un mur seulement s'il rapporte gros, ou si l'adversaire menace d'arriver
        if od <= 2:
            need = 1.0
        elif od <= 4:
            need = 1.8 - 0.5 * self.aggr
        elif od < my and od <= 6:
            need = 3.0 - 0.5 * self.aggr
        else:
            need = 5.0
        need += max(0, 6 - g.walls_left[p]) * 0.25 * (1 if od > 3 else 0)   # garder une réserve
        if g.walls_left[p] <= 4 and od > 2:
            need = 99                      # les 4 derniers bâtons : seulement pour bloquer in extremis
        if od > 4 and g.walls_left[p] <= 7:
            need += 1.5
        if best_w is not None and best_s >= need and self.rng.random() < 0.85:
            return ("wall", best_w)
        mv = g.moves(p)
        mv.sort(key=lambda c: (g.dist_from(p, c), self.rng.random()))
        return ("move", mv[0])


def simulate(seed):
    rng = random.Random(seed)
    g = Game()
    bots = [Bot(rng, rng.uniform(0.2, 0.8)), Bot(rng, rng.uniform(0.2, 0.8))]
    turn = rng.randint(0, 1)
    log = []
    for _ in range(300):
        act = bots[turn].play(g, turn)
        if act[0] == "wall":
            w = act[1]
            g.walls.append(w); g.blocked |= set(g.edges_of(w)); g.walls_left[turn] -= 1
            log.append(dict(p=turn, kind="wall", wall=w))
        else:
            frm = g.pos[turn]; g.pos[turn] = act[1]
            log.append(dict(p=turn, kind="move", frm=frm, to=act[1]))
            if act[1][0] == g.goal[turn]:
                return log, turn, g
        turn = 1 - turn
    return log, None, g


def choose_game(seed):
    """Partie de 40 à 90 coups, serrée à la fin (le perdant à 3 cases ou moins)."""
    best = None
    for k in range(60):
        log, win, g = simulate(seed * 1000 + k)
        if win is None:
            continue
        n = len(log)
        loser_d = g.dist(1 - win)
        walls = sum(1 for e in log if e["kind"] == "wall")
        late = sum(1 for e in log[int(n * 0.6):] if e["kind"] == "wall")
        # changements de leader (qui a le moins de cases à faire)
        gg = Game(); lead = 0; changes = 0
        for e in log:
            if e["kind"] == "wall":
                gg.walls.append(e["wall"]); gg.blocked |= set(gg.edges_of(e["wall"]))
            else:
                gg.pos[e["p"]] = e["to"]
            d0, d1 = gg.dist(0), gg.dist(1)
            l = (d0 < d1) - (d0 > d1)
            if l and lead and l != lead:
                changes += 1
            if l:
                lead = l
        sc = (abs(n - 80) / 12 + max(0, loser_d - 1) * 2.0 - min(changes, 6) * 0.6
              + max(0, 3 - late) * 0.8 + max(0, walls - 14) * 0.7)
        if best is None or sc < best[0]:
            best = (sc, log, win, seed * 1000 + k)
        if sc < -1.5:
            break
    return best[1], best[2], best[3]


# ------------------------------------------------------------------ rendu
def ease(x):
    x = min(max(x, 0.0), 1.0); return x * x * (3 - 2 * x)


class Painter:
    def __init__(self, S):
        self.S = S
        self.w, self.h = int(W * S), int(H * S)
        self.cell = 96 * S; self.gap = 12 * S
        self.pitch = self.cell + self.gap
        bw = N * self.pitch - self.gap
        self.x0 = (self.w - bw) / 2; self.y0 = 520 * S
        self.F = lambda path, size: ImageFont.truetype(path, max(8, int(size * S)))
        self.bg = self._background()
        self.ball = {p: self._ball(col) for p, col in ((0, RED), (1, BLUE))}

    def cc(self, rc):            # centre d'une case (ligne, colonne)
        r, c = rc
        return (self.x0 + c * self.pitch + self.cell / 2, self.y0 + r * self.pitch + self.cell / 2)

    def _background(self):
        S = self.S
        yy, xx = np.mgrid[0:self.h, 0:self.w].astype("f4")
        v = 1 - 0.45 * (((xx - self.w / 2) / self.w) ** 2 + ((yy - self.h * 0.45) / self.h) ** 2) * 2.2
        bg = np.stack([0.05 * v, 0.055 * v, 0.075 * v], -1)
        img = Image.fromarray((np.clip(bg, 0, 1) * 255).astype(np.uint8)).convert("RGBA")
        d = ImageDraw.Draw(img)
        # socle du plateau
        bx0, by0 = self.x0 - 22 * S, self.y0 - 22 * S
        bx1, by1 = self.x0 + N * self.pitch - self.gap + 22 * S, self.y0 + N * self.pitch - self.gap + 22 * S
        sh = Image.new("L", img.size, 0)
        ImageDraw.Draw(sh).rounded_rectangle([bx0 + 10 * S, by0 + 18 * S, bx1 + 10 * S, by1 + 18 * S], radius=28 * S, fill=170)
        img.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(18 * S)))
        d.rounded_rectangle([bx0, by0, bx1, by1], radius=28 * S, fill=(30, 33, 42, 255))
        for r in range(N):
            for c in range(N):
                x, y = self.x0 + c * self.pitch, self.y0 + r * self.pitch
                col = (52, 56, 70)
                if r == N - 1: col = tuple(int(30 + k * 0.28) for k in RED)    # arrivée du joueur 0
                if r == 0: col = tuple(int(30 + k * 0.28) for k in BLUE)       # arrivée du joueur 1
                d.rounded_rectangle([x, y, x + self.cell, y + self.cell], radius=14 * S, fill=col + (255,))
                d.rounded_rectangle([x + 3 * S, y + 3 * S, x + self.cell - 3 * S, y + self.cell * 0.45],
                                    radius=12 * S, fill=tuple(min(255, k + 8) for k in col) + (255,))
        return img

    def _ball(self, col):
        S = self.S; R = int(34 * S); n = 4 * R
        yy, xx = np.mgrid[0:n, 0:n].astype("f4")
        lx, ly = (xx - n / 2) / R, (yy - n / 2) / R
        dd = np.hypot(lx, ly)
        nz = np.sqrt(np.clip(1 - lx ** 2 - ly ** 2, 0, 1))
        lam = np.clip(-0.45 * lx - 0.6 * ly + 0.65 * nz, 0, 1)
        base = np.array(col, "f4")
        c = base * (0.35 + 0.75 * lam[..., None])
        spec = np.clip(-0.35 * lx - 0.55 * ly + 0.76 * nz, 0, 1) ** 40 * 255
        c = np.clip(c + spec[..., None], 0, 255)
        a = np.clip((1 - dd) * R / 1.2, 0, 1)
        glow = np.exp(-np.maximum(dd - 1, 0) * 2.2) * 0.45 * (dd > 1)
        rgb = np.where((a > 0)[..., None], c, base)
        al = np.maximum(a, glow)
        return Image.fromarray(np.dstack([rgb, al * 255]).astype(np.uint8), "RGBA")

    def wall_rect(self, w, grow=1.0):
        o, r, c = w; S = self.S
        th = 12 * S
        if o == "h":
            y = self.y0 + (r + 1) * self.pitch - self.gap / 2
            x1 = self.x0 + c * self.pitch; x2 = x1 + 2 * self.pitch - self.gap
            m = (x1 + x2) / 2; hl = (x2 - x1) / 2 * grow
            return [m - hl, y - th / 2, m + hl, y + th / 2]
        x = self.x0 + (c + 1) * self.pitch - self.gap / 2
        y1 = self.y0 + r * self.pitch; y2 = y1 + 2 * self.pitch - self.gap
        m = (y1 + y2) / 2; hl = (y2 - y1) / 2 * grow
        return [x - th / 2, m - hl, x + th / 2, m + hl]

    def frame(self, st, t, title_alpha=1.0, banner=None):
        S = self.S
        img = self.bg.copy()
        glow = Image.new("RGBA", img.size, (0, 0, 0, 0)); gd = ImageDraw.Draw(glow)
        d = ImageDraw.Draw(img)
        for (w, p, born) in st["walls"]:
            k = ease((t - born) / 0.22)
            col = RED if p == 0 else BLUE
            rect = self.wall_rect(w, 0.3 + 0.7 * k)
            flash = max(0.0, 1 - (t - born) / 0.5)
            gd.rounded_rectangle([rect[0] - 6 * S, rect[1] - 6 * S, rect[2] + 6 * S, rect[3] + 6 * S],
                                 radius=10 * S, fill=col + (int(110 + 140 * flash),))
        img.alpha_composite(glow.filter(ImageFilter.GaussianBlur(9 * S)))
        for (w, p, born) in st["walls"]:
            k = ease((t - born) / 0.22)
            col = RED_L if p == 0 else BLUE_L
            d.rounded_rectangle(self.wall_rect(w, 0.3 + 0.7 * k), radius=6 * S, fill=col + (255,))
        # chemin le plus court de chaque bille, en pointillés
        if "paths" in st:
            for p in (0, 1):
                col = RED if p == 0 else BLUE
                for k, cell in enumerate(st["paths"][p][1:]):
                    x, y = self.cc(cell); r_ = 5 * S
                    d.ellipse([x - r_, y - r_, x + r_, y + r_], fill=col + (150,))
        # billes
        for p in (0, 1):
            x, y = st["ball"][p]
            hop = st["hop"][p]
            sp = self.ball[p]
            sh = Image.new("L", img.size, 0)
            ImageDraw.Draw(sh).ellipse([x - 30 * S, y + 22 * S, x + 30 * S, y + 36 * S], fill=120)
            img.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(5 * S)))
            img.alpha_composite(sp, (int(x - sp.width / 2), int(y - sp.height / 2 - hop * 26 * S)))
        # titre + HUD
        F = self.F
        def ctext(txt, font, y, fill):
            tw = d.textlength(txt, font=font); d.text(((self.w - tw) / 2, y), txt, font=font, fill=fill)
        ctext("Who Escapes First?", F(FONT_BOLD, 74), 110 * S, (242, 236, 226))
        ctext("each turn: move 1 step or place a wall", F(FONT_SEMI, 32), 205 * S, (150, 160, 185))
        hy = 290 * S
        for p, (nm, col, xx) in enumerate(((NAMES[0], RED, 0.27), (NAMES[1], BLUE, 0.73))):
            cx = self.w * xx
            f1 = F(FONT_SEMI, 30)
            d.text((cx - d.textlength(nm, font=f1) / 2, hy), nm, font=f1, fill=col)
            if "dist" in st:     # cases restantes avant la sortie
                dv = st["dist"][p]; pv = st["prev_dist"][p]
                f3 = F(FONT_BOLD, 64)
                txt = f"{dv}"
                d.text((cx - d.textlength(txt, font=f3) / 2 - 30 * S, hy + 92 * S), txt, font=f3, fill=(242, 236, 226))
                f4 = F(FONT_SEMI, 26)
                d.text((cx + d.textlength(txt, font=f3) / 2 - 22 * S, hy + 122 * S), "steps", font=f4, fill=(150, 160, 185))
                if dv > pv and st["since"] < 0.9:
                    f5 = F(FONT_BOLD, 34)
                    d.text((cx + 70 * S, hy + 96 * S), f"+{dv - pv}", font=f5, fill=(255, 90, 90))
            n = st["walls_left"][p]
            bw, bh, sp_ = 10 * S, 34 * S, 7 * S
            tot = 10 * bw + 9 * sp_
            for k in range(10):
                x = cx - tot / 2 + k * (bw + sp_)
                c2 = col if k < n else (60, 64, 78)
                d.rounded_rectangle([x, hy + 48 * S, x + bw, hy + 48 * S + bh], radius=3 * S, fill=c2)
        # indicateur de tour
        p = st["turn"]
        if p is not None and banner is None:
            x, y = st["ball"][p]
            r = (44 + 4 * math.sin(t * 8)) * S
            d.ellipse([x - r, y - r, x + r, y + r], outline=(RED if p == 0 else BLUE) + (255,), width=max(1, int(3 * S)))
        if banner:
            txt, col, a = banner
            f2 = F(FONT_BOLD, 96)
            lay = Image.new("RGBA", img.size, (0, 0, 0, 0)); ld = ImageDraw.Draw(lay)
            tw = ld.textlength(txt, font=f2)
            ld.text(((self.w - tw) / 2, 1480 * S), txt, font=f2, fill=col + (int(255 * a),))
            img.alpha_composite(lay)
        return img.convert("RGB")


# ------------------------------------------------------------------ audio
def make_audio(dur, events, seed, tension=None):
    n = int(dur * SR); buf = np.zeros(n + SR * 2, "f4")
    t = np.arange(len(buf)) / SR
    rng = np.random.default_rng(seed)
    # courbe de tension 0..1 (proximité de l'arrivée la plus proche), lissée
    if tension:
        tk = np.array([x[0] for x in tension]); tv = np.array([x[1] for x in tension])
        T = np.interp(t, tk, tv)
    else:
        T = np.clip(t / max(dur, 1), 0, 1)
    a_ = 1 - np.exp(-1 / (1.5 * SR)); T = np.array(T, "f8")
    from scipy.signal import lfilter
    T = lfilter([a_], [1, -(1 - a_)], T)
    # 1) drone grave mineur, dissonance (seconde mineure) qui grandit avec la tension
    for f, g in ((73.42, 1.0), (110.0, 0.6), (77.78, 0.0)):   # Ré, La, Mib
        amp = 0.05 * (g + (1 - g) * T if g < 1 else 1) if f != 77.78 else 0.045 * T ** 1.5
        w = np.sin(2 * np.pi * f * t) + 0.5 * np.sin(2 * np.pi * 2 * f * t + 0.3) + 0.25 * np.sin(2 * np.pi * 3 * f * t)
        buf += (w * amp * (0.8 + 0.2 * np.sin(2 * np.pi * 0.13 * t))).astype("f4")
    # 2) tic-tac d'horloge qui accélère avec la tension
    rate = 2.0 + 3.0 * T          # 2 à 5 tics / seconde
    ph = np.cumsum(rate) / SR
    ticks = np.nonzero(np.diff(np.floor(ph)) > 0)[0]
    for i, st in enumerate(ticks):
        if st / SR > dur: break
        L = int(0.04 * SR); ts = np.arange(L) / SR
        f = 2400 if i % 2 == 0 else 1800
        w = (np.sin(2 * np.pi * f * ts) + rng.normal(0, 0.6, L)) * np.exp(-ts * 160) * 0.06
        e = min(L, len(buf) - st); buf[st:st + e] += w[:e]
    # 3) basse pulsée en croches (Ré Ré Ré Mib), volume et densité montent avec la tension
    step = 0.25; notes = [36.71, 36.71, 36.71, 38.89, 36.71, 36.71, 43.65, 38.89]
    for k in range(int(dur / step)):
        st = int(k * step * SR); Tk = T[min(st, len(T) - 1)]
        if Tk < 0.25 and k % 2: continue
        f = notes[k % 8] * 2; L = int(0.22 * SR); ts = np.arange(L) / SR
        saw = 2 * ((f * ts) % 1) - 1
        saw = np.convolve(saw, np.ones(18) / 18, "same")
        w = saw * np.exp(-ts * 9) * (0.08 + 0.12 * Tk)
        if k % 4 == 0:  # coup sourd sur le temps
            w = w + np.sin(2 * np.pi * (50 + 70 * np.exp(-ts * 35)) * ts) * np.exp(-ts * 16) * (0.10 + 0.10 * Tk)
        e = min(L, len(buf) - st); buf[st:st + e] += w[:e]
    # 4) trémolo de cordes aigu + souffle montant dans le dernier tiers de tension
    hi = np.clip((T - 0.55) / 0.45, 0, 1)
    trem = 0.5 + 0.5 * np.sin(2 * np.pi * 12 * t)
    for f in (587.33, 622.25):
        buf += (np.sin(2 * np.pi * f * t + 0.4 * np.sin(2 * np.pi * 5 * t)) * trem * hi * 0.022).astype("f4")
    nz = rng.normal(0, 1, len(buf)); nz = nz - np.convolve(nz, np.ones(6) / 6, "same")
    buf += (nz * hi ** 2 * 0.02).astype("f4")
    # silence net juste avant la victoire (coupure dramatique)
    tw = [x[0] for x in events if x[1] == "win"]
    if tw:
        cut = (t > tw[0] - 0.12)
        buf[cut] *= np.clip((t[cut] - tw[0] - 1.2) / 0.8, 0, 1).astype("f4")
    # bruitages
    scale = [293.66, 311.13, 349.23, 392.0, 415.3, 466.16, 523.25, 587.33, 622.25, 698.46]
    for (tt, kind, p, prog) in events:
        st = int(tt * SR)
        if kind == "move":
            # la note monte à mesure que la bille approche de son arrivée (tension)
            f = scale[min(prog, len(scale) - 1)] * (1.0 if p == 0 else 0.75)
            if p == 0:   # joueur 0 : marimba boisé
                L = int(0.5 * SR); ts = np.arange(L) / SR
                w = (np.sin(2 * np.pi * f * ts) * np.exp(-ts * 9) + 0.35 * np.sin(2 * np.pi * 4 * f * ts) * np.exp(-ts * 40)
                     + 0.15 * np.sin(2 * np.pi * 10 * f * ts) * np.exp(-ts * 90)) * 0.33
            else:        # joueur 1 : cloche de verre
                L = int(0.9 * SR); ts = np.arange(L) / SR
                w = (np.sin(2 * np.pi * f * ts) + 0.5 * np.sin(2 * np.pi * 2.76 * f * ts) * np.exp(-ts * 6)
                     + 0.25 * np.sin(2 * np.pi * 5.4 * f * ts) * np.exp(-ts * 14)) * np.exp(-ts * 4.5) * 0.24
            # petit roulement de bille pendant le déplacement
            Lr = int(0.25 * SR); nz = rng.normal(0, 1, Lr)
            nz = np.convolve(nz, np.ones(12) / 12, "same") * np.sin(np.linspace(0, np.pi, Lr)) * 0.05
            sr0 = max(0, st - Lr); e_ = min(Lr, len(buf) - sr0); buf[sr0:sr0 + e_] += nz[:e_]
        elif kind == "beat":   # battement de cœur quand quelqu'un est à 2 cases
            L = int(0.45 * SR); ts = np.arange(L) / SR; w = np.zeros(L)
            for o_ in (0.0, 0.16):
                k0 = int(o_ * SR); tt_ = ts[:L - k0]
                w[k0:] += np.sin(2 * np.pi * (48 + 30 * np.exp(-tt_ * 25)) * tt_) * np.exp(-tt_ * 14) * (0.5 if o_ == 0 else 0.35)
        elif kind == "wall":   # « clac » de bâton posé
            L = int(0.25 * SR); ts = np.arange(L) / SR
            nz = rng.normal(0, 1, L)
            nz = nz - np.convolve(nz, np.ones(4) / 4, "same")
            w = nz * np.exp(-ts * 55) * 0.5 + np.sin(2 * np.pi * (70 + 90 * np.exp(-ts * 30)) * ts) * np.exp(-ts * 12) * 0.6
        else:                  # victoire
            L = int(2.0 * SR); ts = np.arange(L) / SR; w = np.zeros(L)
            w += np.sin(2 * np.pi * (45 + 80 * np.exp(-ts * 20)) * ts) * np.exp(-ts * 5) * 0.7
            w += rng.normal(0, 1, L) * np.exp(-ts * 12) * 0.15
            for k, f in enumerate([293.66, 369.99, 440.0, 587.33, 739.99]):
                o = int(k * 0.06 * SR)
                w[o:] += np.sin(2 * np.pi * f * ts[:L - o]) * np.exp(-ts[:L - o] * 1.6) * 0.18
        e = min(len(w), len(buf) - st)
        if e > 0: buf[st:st + e] += w[:e]
    out = buf[:n]; out = np.tanh(out / (np.max(np.abs(out)) or 1) * 1.2) * 0.85
    return out


# ------------------------------------------------------------------ orchestration
def generate(seed, out_path, fast=False, length=60.0):
    log, win, gseed = choose_game(seed)
    set_palette(seed)
    S = 0.5 if fast else 1.0
    P = Painter(S)
    intro, outro = 1.2, 3.5
    # replay : distances / chemins après chaque coup, pour le HUD, les pointillés et le ralenti
    gg = Game(); states = [(gg.path(0), gg.path(1), gg.dist(0), gg.dist(1))]
    for e in log:
        if e["kind"] == "wall":
            gg.walls.append(e["wall"]); gg.blocked |= set(gg.edges_of(e["wall"]))
        else:
            gg.pos[e["p"]] = e["to"]
        states.append((gg.path(0), gg.path(1), gg.dist(0), gg.dist(1)))
    slow = [min(states[i][2], states[i][3]) <= 2 for i in range(len(log))]
    base = 0.5
    durs = [base * (2.0 if sl else 1.0) for sl in slow]
    t_ = intro
    for e, dd in zip(log, durs):
        e["t"] = t_; e["dur"] = dd; t_ += dd
    td = base
    total = t_ + outro
    g = Game()
    st = dict(walls=[], walls_left=[10, 10], turn=log[0]["p"], ball={0: P.cc(g.pos[0]), 1: P.cc(g.pos[1])}, hop={0: 0, 1: 0})
    events = []
    for i, e in enumerate(log):
        prog = (e["to"][0] if e["p"] == 0 else N - 1 - e["to"][0]) if e["kind"] == "move" else 0
        events.append((e["t"] + (0.5 * min(e["dur"], 0.6) if e["kind"] == "move" else 0.0), e["kind"], e["p"], prog))
        if slow[i]:
            events.append((e["t"], "beat", e["p"], 0))
    t_win = t_
    events.append((t_win, "win", win, 0))
    tmp = tempfile.mkdtemp()
    vid, wav = os.path.join(tmp, "v.mp4"), os.path.join(tmp, "a.wav")
    pr = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{P.w}x{P.h}", "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast",
                           "-crf", "21", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    nf = int(total * FPS); li = 0
    pos = [g.pos[0], g.pos[1]]
    for f in range(nf):
        t = f / FPS
        while li < len(log) and log[li]["t"] <= t:
            e = log[li]
            if e["kind"] == "wall":
                st["walls"].append((e["wall"], e["p"], e["t"])); st["walls_left"][e["p"]] -= 1
            li += 1
        # animation des billes : chaque déplacement dure ~60 % d'un coup
        st["hop"] = {0: 0, 1: 0}
        for p in (0, 1):
            cur = None
            for e in log[:li]:
                if e["kind"] == "move" and e["p"] == p:
                    cur = e
            if cur is None:
                st["ball"][p] = P.cc(Game().pos[p]); continue
            k = ease((t - cur["t"]) / (0.75 * min(cur["dur"], 0.6)))
            a, b = P.cc(cur["frm"]), P.cc(cur["to"])
            st["ball"][p] = (a[0] + (b[0] - a[0]) * k, a[1] + (b[1] - a[1]) * k)
            st["hop"][p] = math.sin(math.pi * k) if 0 < k < 1 else 0
        st["turn"] = log[li]["p"] if li < len(log) else None
        stt = states[li]
        st["paths"] = (stt[0], stt[1]); st["dist"] = (stt[2], stt[3])
        st["prev_dist"] = (states[max(li - 1, 0)][2], states[max(li - 1, 0)][3])
        st["since"] = t - (log[li - 1]["t"] if li > 0 else 0)
        st["tense"] = li < len(log) and slow[li]
        banner = None
        if t >= t_win:
            a = min(1, (t - t_win) / 0.4)
            banner = (f"{NAMES[win]} ESCAPES!", RED if win == 0 else BLUE, a)
        pr.stdin.write(np.asarray(P.frame(st, t, banner=banner)).tobytes())
    pr.stdin.close(); pr.wait()
    tension = [(0.0, 0.0)] + [(e["t"], float(np.clip((7 - min(s[2], s[3])) / 6, 0, 1)))
                              for e, s in zip(log, states[1:])] + [(total, 0.0)]
    audio = make_audio(total, events, seed, tension)
    with wave.open(wav, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((audio * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", wav, "-c:v", "copy", "-c:a", "aac",
                    "-b:a", "128k", "-shortest", out_path], check=True)
    info = dict(game="quoridor", seed=seed, game_seed=gseed, result=NAMES[win].lower(), colors=list(NAMES),
                moves=len(log), walls=sum(1 for e in log if e["kind"] == "wall"), duration=round(total, 2))
    with open(os.path.splitext(out_path)[0] + ".json", "w") as fh:
        json.dump(info, fh, indent=2)
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="quoridor.mp4")
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args()
    print(generate(a.seed, a.out, a.fast))
