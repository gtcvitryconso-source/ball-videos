#!/usr/bin/env python3
"""
Jeu « roll » : un petit bloc de cubes roule sur le sol et ramasse les cubes qu'il croise.
En les ramassant il grossit, passe par des formes bizarres… et finit par devenir un objet fini
(une maison). Le nom n'apparaît qu'à la fin.

Usage :
  python3 code/roll.py --seed 1 --out a.mp4 [--model house] [--fast]
"""
import argparse, json, math, os, subprocess, tempfile, sys
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from blocks import (Vox, PALETTES, GLASS, lin, Renderer, ortho, look_at, rot_matrices, F, FONT_BOLD,
                    FONT_SEMI, text_img, paste, Audio, note, ease_io, FPS)


# ------------------------------------------------------------------ modèles
def m_house():
    V = Vox()
    V.box(-4, 4, 0, 4, -3, 3, "b")                      # murs
    for k in range(5):                                  # toit à deux pans (faîtage selon x)
        V.box(-5, 5, 5 + k, 5 + k, -4 + k, 4 - k, "a")
    for k in range(4):                                  # pignons
        V.box(-4, 4, 5 + k, 5 + k, -3 + k, 3 - k, "b")
    V.box(-1, 0, 0, 2, 3, 3, "c")                       # porte
    V.box(-3, -2, 2, 3, 3, 3, "w"); V.box(2, 3, 2, 3, 3, 3, "w")     # fenêtres
    V.box(-3, -2, 2, 3, -3, -3, "w"); V.box(2, 3, 2, 3, -3, -3, "w")
    V.box(4, 4, 2, 3, -1, 0, "w"); V.box(-4, -4, 2, 3, -1, 0, "w")
    V.box(2, 3, 7, 9, -2, -1, "c")                      # cheminée
    return V, "HOUSE"


MODELS = {"house": m_house}


# ------------------------------------------------------------------ quaternions
def axis_angle(ax, a):
    ax = ax / (np.linalg.norm(ax) + 1e-9)
    x, y, z = ax; c, s = math.cos(a), math.sin(a); C = 1 - c
    return np.array([[c + x * x * C, x * y * C - z * s, x * z * C + y * s],
                     [y * x * C + z * s, c + y * y * C, y * z * C - x * s],
                     [z * x * C - y * s, z * y * C + x * s, c + z * z * C]], "f8")


def m2q(m):
    t = np.trace(m)
    if t > 0:
        s = math.sqrt(t + 1) * 2
        q = [0.25 * s, (m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s]
    elif m[0, 0] > m[1, 1] and m[0, 0] > m[2, 2]:
        s = math.sqrt(1 + m[0, 0] - m[1, 1] - m[2, 2]) * 2
        q = [(m[2, 1] - m[1, 2]) / s, 0.25 * s, (m[0, 1] + m[1, 0]) / s, (m[0, 2] + m[2, 0]) / s]
    elif m[1, 1] > m[2, 2]:
        s = math.sqrt(1 + m[1, 1] - m[0, 0] - m[2, 2]) * 2
        q = [(m[0, 2] - m[2, 0]) / s, (m[0, 1] + m[1, 0]) / s, 0.25 * s, (m[1, 2] + m[2, 1]) / s]
    else:
        s = math.sqrt(1 + m[2, 2] - m[0, 0] - m[1, 1]) * 2
        q = [(m[1, 0] - m[0, 1]) / s, (m[0, 2] + m[2, 0]) / s, (m[1, 2] + m[2, 1]) / s, 0.25 * s]
    q = np.array(q); return q / np.linalg.norm(q)


def q2m(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def slerp(a, b, t):
    d = float(np.dot(a, b))
    if d < 0: b, d = -b, -d
    if d > 0.9995:
        q = a + t * (b - a); return q / np.linalg.norm(q)
    th = math.acos(d)
    return (math.sin((1 - t) * th) * a + math.sin(t * th) * b) / math.sin(th)


# ------------------------------------------------------------------ vidéo
def generate(seed, out_path, model="house", fast=False):
    rng = np.random.default_rng(seed)
    V, label = MODELS[model]()
    vox = V.shell()
    pal = PALETTES[seed % len(PALETTES)]
    cmap = {"a": lin(pal[3]), "b": lin(pal[4]), "c": lin(pal[5]), "w": lin(GLASS)}
    keys = list(vox)
    P = np.array(keys, "f8"); P[:, 1] += 0.5
    COL = np.array([cmap[vox[k]] for k in keys], "f4")
    N = len(P)
    cen = P.mean(0)
    L = P - cen                                      # coordonnées locales autour du centre

    # ordre de ramassage : croissance connexe à partir d'un cube de départ (la boule reste d'un seul tenant)
    import heapq
    late = {k: (vox[k] in ("w", "c")) for k in keys}          # porte/fenêtres/cheminée plutôt à la fin
    idx = {k: i for i, k in enumerate(keys)}
    seed_k = keys[int(np.argmin(np.linalg.norm(L, axis=1)))]
    sp = np.array(seed_k, "f8")
    noise = rng.uniform(0, 2.0, N)
    def key(k):
        return np.linalg.norm((np.array(k) - sp) * [1, 1.15, 1]) + noise[idx[k]] + (4.0 if late[k] else 0)
    seen = {seed_k}; heap = [(0.0, seed_k)]; seq = []
    while heap:
        _, k = heapq.heappop(heap); seq.append(idx[k])
        x, y, z = k
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    nk = (x + dx, y + dy, z + dz)
                    if nk in idx and nk not in seen:
                        seen.add(nk); heapq.heappush(heap, (key(nk), nk))
    for i in range(N):                                         # au cas où (morceaux isolés)
        if i not in set(seq): seq.append(i)
    order = np.array(seq)
    L, COL, P = L[order], COL[order], P[order]
    N0 = 4                                           # bloc de départ
    T_START, T_END = 1.3, 12.0
    u = np.linspace(0, 1, N - N0)
    HOP = 0.28
    T_ATT = np.concatenate([np.full(N0, -HOP), T_START + (T_END - T_START) * u ** 1.3])
    T_SETTLE = T_END + HOP + 0.15                    # la boule se redresse
    T_REVEAL = T_SETTLE + 1.3
    DUR = T_REVEAL + 3.0
    nf = int(DUR * FPS)
    times = np.arange(nf) / FPS

    # pivot (centre du bloc déjà formé) et rayon, image par image
    NATT = np.array([max(N0, int((T_ATT + HOP <= t).sum())) for t in times])
    PIV = np.zeros((nf, 3)); p_s = L[:N0].mean(0)
    for i in range(nf):
        tgt_p = L[:NATT[i]].mean(0)
        p_s = p_s + (tgt_p - p_s) * 0.08
        PIV[i] = p_s
    RAD = np.array([max(1.2, float(np.linalg.norm(L[:NATT[i]] - PIV[i], axis=1).max()) + 0.5) for i in range(nf)])
    def radius(t):
        return RAD[min(nf - 1, int(t * FPS))]

    # trajectoire + rotation (roulement) précalculées
    C = np.zeros((nf, 3)); Rm = np.zeros((nf, 3, 3)); head = np.zeros(nf); rads = np.zeros(nf)
    pos = np.zeros(3); R = np.eye(3)
    hd = rng.uniform(0, 2 * np.pi); ph = rng.uniform(0, 10, 3)
    for i, t in enumerate(times):
        r = radius(t); rads[i] = r
        if t < T_SETTLE:
            hd += (0.55 * math.sin(0.41 * t + ph[0]) + 0.35 * math.sin(0.93 * t + ph[1])) / FPS
            v = 4.0 + 0.8 * r
            dirv = np.array([math.cos(hd), 0, math.sin(hd)])
            pos = pos + dirv * v / FPS
            axis = np.cross([0, 1, 0], dirv)         # axe de roulement
            R = axis_angle(axis, v / r / FPS) @ R
            R = axis_angle(np.array([0, 1, 0]), 0.25 * math.sin(1.3 * t + ph[2]) / FPS) @ R
        C[i] = pos; Rm[i] = R; head[i] = hd
    # redressement final : on tourne vers l'orientation droite
    i0 = int(T_SETTLE * FPS); q0 = m2q(Rm[i0 - 1])
    yaw_end = math.atan2(Rm[i0 - 1][0, 2], Rm[i0 - 1][2, 2])
    q1 = m2q(axis_angle(np.array([0, 1, 0]), yaw_end))
    for i in range(i0, nf):
        s = ease_io((times[i] - T_SETTLE) / 0.9)
        Rm[i] = q2m(slerp(q0, q1, float(s)))
    Rfin = Rm[-1]

    # hauteur : la boule repose sur le sol (cube le plus bas à y=0.5)
    def ground_y(i, n_att):
        w = (L[:n_att] - PIV[i]) @ Rm[i].T
        return 0.62 - w[:, 1].min()

    # position au sol des cubes à ramasser : sur le chemin, juste devant la boule au moment du ramassage
    # (la boule roule dessus et les colle à elle)
    FLOOR = np.zeros((N, 3)); YAW0 = rng.uniform(0, 2 * np.pi, N)
    for j in range(N0, N):
        i = min(nf - 1, int(T_ATT[j] * FPS))
        fwd = np.array([math.cos(head[i]), 0, math.sin(head[i])])
        side = np.array([-fwd[2], 0, fwd[0]])
        p = C[i] + fwd * (rads[i] * 0.8 + rng.uniform(0.2, 1.0)) + side * rng.uniform(-0.95, 0.95) * rads[i]
        FLOOR[j] = (p[0], 0.5, p[2])
    FLOOR[:N0] = C[0]

    # rendu
    W, H = (540, 960) if fast else (1080, 1920)
    Rd = Renderer(W, H, 1024 if fast else 2048)
    k = W / 1080
    sky = lin((176, 190, 208))
    fa, fb = lin((124, 138, 160)), lin((112, 126, 148))
    ldir = np.array([-0.45, 1.0, 0.55]); ldir /= np.linalg.norm(ldir)

    t_title = text_img("WHAT WILL IT BECOME?", F(FONT_BOLD, int(76 * k)), stroke=int(5 * k), shadow=int(10 * k))
    t_sub = text_img("Guess before the end", F(FONT_SEMI, int(54 * k)), fill=(255, 245, 225), stroke=int(4 * k), shadow=int(8 * k))
    t_label = text_img(label, F(FONT_BOLD, int(230 * k)), stroke=int(10 * k), shadow=int(16 * k))

    # audio
    A = Audio(DUR)
    beat = 60 / 116
    bass = [110.0, 110.0, 87.31, 98.0]
    for b in range(int(DUR / beat) + 1):
        t = b * beat
        if T_REVEAL - 0.2 < t < T_REVEAL + 0.1:
            continue
        A.tone(t, 55, 0.35, 0.55, 14, harm=0.1)
        if b % 2 == 0:
            A.tone(t, bass[(b // 4) % 4], beat * 1.8, 0.16, 2.2, harm=0.4, attack=0.02)
    for j in range(N0, N):
        kk = int((j - N0) / (N - N0) * 12)
        A.tone(float(T_ATT[j] + HOP), note(392, kk), 0.12, 0.10, 45, harm=0.5)
        A.noise(float(T_ATT[j] + HOP), 0.03, 0.06, 120, lp=3, seed=1000 + j)
    for j, f in enumerate([523.25, 659.25, 783.99, 1046.5]):
        A.tone(T_REVEAL + j * 0.07, f, 1.8, 0.22, 2.0, harm=0.3)
    A.noise(T_REVEAL - 0.35, 0.5, 0.12, 4, lp=6, seed=9, attack=0.3)

    tmp = tempfile.mkdtemp(); wav = os.path.join(tmp, "a.wav"); A.save(wav)
    ff = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast" if fast else "medium",
                           "-crf", "20", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-shortest",
                           "-movflags", "+faststart", out_path], stdin=subprocess.PIPE)

    cam_c = C[0].copy(); cam_ang = head[0] + 2.3; cam_r = 13.5
    for i, t in enumerate(times):
        n_att = int((T_ATT + HOP <= t).sum())
        n_att = max(N0, n_att)
        cy = ground_y(i, n_att)
        if t > T_REVEAL:                                     # petit saut final
            h = (t - T_REVEAL) / 0.5
            if h < 1: cy += math.sin(math.pi * h) * 1.4
        ctr = np.array([C[i][0], cy, C[i][2]])
        world = ctr + (L - PIV[i]) @ Rm[i].T                            # place de chaque cube sur la boule
        pos = FLOOR.copy()
        att = T_ATT + HOP <= t
        pos[att] = world[att]
        fl = (T_ATT <= t) & ~att                             # en vol vers la boule
        if fl.any():
            s = ((t - T_ATT[fl]) / HOP)[:, None]
            e = s * s * (3 - 2 * s)
            pos[fl] = FLOOR[fl] * (1 - e) + world[fl] * e
            pos[fl, 1] += np.sin(np.pi * s[:, 0]) * 1.2
        # orientation des cubes
        M = np.zeros((N, 4, 4), "f4")
        Rl = rot_matrices(YAW0.astype("f4"), np.zeros(N, "f4"), np.zeros(N, "f4")).astype("f8")
        Rl[att] = Rm[i]
        if fl.any():
            Rl[fl] = Rm[i]
        since = t - (T_ATT + HOP)
        pulse = np.where(att & (since < 0.18), 0.22 * np.sin(np.pi * np.clip(since / 0.18, 0, 1)), 0.0)
        sc = np.where(att, 0.985, 0.95) + pulse
        M[:, :3, :3] = Rl * sc[:, None, None]
        M[:, :3, 3] = pos; M[:, 3, 3] = 1
        inst = np.concatenate([M.transpose(0, 2, 1).reshape(N, 16), COL], 1)

        # caméra : suit la boule de près, recule quand elle grossit
        r = rads[i]
        cam_c += (ctr - cam_c) * 0.12
        if t < T_SETTLE:
            want = head[i] + 2.4
        else:
            want = math.atan2(Rfin[2, 2], Rfin[0, 2]) + 0.6   # trois-quarts avant de la maison
        dlt = (want - cam_ang + math.pi) % (2 * math.pi) - math.pi
        cam_ang += dlt * (0.03 if t < T_SETTLE else 0.06)
        cam_r += ((10.0 + r * 3.0) - cam_r) * 0.05
        tgt = cam_c + np.array([0, r * 0.35, 0])
        eye = tgt + np.array([cam_r * math.cos(cam_ang), cam_r * 0.55, cam_r * math.sin(cam_ang)])
        lc = np.array([ctr[0], 0, ctr[2]])
        lvp = ortho(r + 16, 1.0, 120.0) @ look_at(lc + ldir * 50, lc)
        frame = Rd.render(inst, tuple(eye), tuple(tgt), 38, ldir, lvp, sky, fa, fb)

        if t < T_REVEAL:
            a_in = min(1, t / 0.4)
            paste(frame, t_title, W / 2, 210 * k, 1.0, a_in)
            paste(frame, t_sub, W / 2, 305 * k, 1.0, a_in)
        else:
            x = (t - T_REVEAL) / 0.35
            scl = (1.0 + 0.25 * math.sin(min(1, x) * math.pi)) * min(1, 0.4 + x)
            paste(frame, t_label, W / 2, 300 * k, scl, min(1, x * 2))
        ff.stdin.write(frame.tobytes())
    ff.stdin.close(); ff.wait()
    info = dict(game="roll", result=label.lower(), model=model, colors=list(pal[:3]), blocks=N, duration=round(DUR, 2))
    json.dump(info, open(os.path.splitext(out_path)[0] + ".json", "w"))
    return info


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", default="roll.mp4")
    ap.add_argument("--model", default="house")
    ap.add_argument("--fast", action="store_true")
    a = ap.parse_args()
    print(json.dumps(generate(a.seed, a.out, a.model, a.fast)))
