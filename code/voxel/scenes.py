import math
import numpy as np
from engine import *

hyp = math.hypot

def wpos(G, p):
    return (G @ np.r_[np.asarray(p, float), 1.0])[:3]

# =====================================================================  1. Christmas tree
class XmasTree(Scene):
    name = "xmas"; word = "CHRISTMAS TREE!"; seed = 3; floorcol = (0.90, 0.93, 0.98)
    az_end = -30; el_end = 10; T_TEXT = 24.6
    music = (392.0, 493.9, 587.3, 784.0, 587.3, 493.9, 440.0, 523.3, 659.3, 880.0, 659.3, 523.3)
    emcol = ((1, 0.85, 0.4, 1), (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0))
    tiers = [(5, 17, 12.5), (14, 26, 10.0), (22, 33, 7.5), (30, 39, 4.8)]
    def rad(s, y):
        b = 0
        for ya, yb, R in s.tiers:
            if ya <= y <= yb: b = max(b, R * (1 - (y - ya) / (yb - ya + 1.5)))
        return b
    def build(s):
        r = s.rng
        for x in range(-19, 20):
            for z in range(-19, 20):
                if hyp(x, z) <= 19.2: s.put(x, 0, z, SNOW)
        for y in range(1, 6):
            for x in range(-2, 3):
                for z in range(-2, 3):
                    if x*x + z*z <= 5: s.put(x, y, z, BROWN)
        for y in range(5, 40):
            rr = s.rad(y)
            for x in range(-13, 14):
                for z in range(-13, 14):
                    d = hyp(x, z)
                    if d <= rr:
                        col = DGREEN if r.random() < 0.35 else GREEN
                        if d > rr - 1.3 and r.random() < 0.07: col = [RED, GOLD, BLUE, PURPLE][r.integers(4)]
                        s.put(x, y, z, col)
        lights = [YEL, RED, CYAN, PINK]
        for h in (0, math.pi):
            for i in range(400):
                y = 6 + i * 0.085
                if y > 38: break
                a = y * 0.55 + h; rr = s.rad(int(y))
                if rr < 1: continue
                s.put(round(rr*math.cos(a)), int(y), round(rr*math.sin(a)), lights[(i // 3) % 4], 0, 2)
        cy = 42
        for dx in range(-4, 5):
            for dy in range(-4, 5):
                ok = abs(dx)+abs(dy) <= 2 or (dx == 0 and abs(dy) <= 4) or (dy == 0 and abs(dx) <= 4) or (abs(dx) == abs(dy) and abs(dx) <= 2)
                if ok:
                    s.put(dx, cy+dy, 0, GOLD, 0, 1)
                    if abs(dx)+abs(dy) <= 2: s.put(dx, cy+dy, 1, GOLD, 0, 1); s.put(dx, cy+dy, -1, GOLD, 0, 1)
        for (gx, gz, w, h, c, rib) in [(13, 6, 4, 3, RED, GOLD), (-12, 9, 3, 4, BLUE, WHITE), (7, -13, 3, 3, GREEN, RED),
                                       (-10, -11, 4, 3, PURPLE, GOLD), (15, -4, 2, 2, GOLD, RED), (2, 15, 3, 2, RED, WHITE)]:
            for x in range(gx - w//2, gx - w//2 + w):
                for z in range(gz - w//2, gz - w//2 + w):
                    for y in range(1, 1 + h):
                        s.put(x, y, z, rib if (x == gx or z == gz) else c)
            s.put(gx, h + 1, gz, rib)
    def night(s, t): return 0.92 * smooth(20.5, 22.5, t)
    def gate(s, t): return ((t - 22.6) / 1.8 * 40 if t > 22.6 else -1.0, 1.0)
    def emk(s, t):
        star = smooth(24.3, 24.5, t) * (1 + 1.5 * math.exp(-max(0, t - 24.4) * 4))
        return (star, 1.0, 0, 0)
    def light(s, t): return ((0, 42, 4), (1, 0.8, 0.4), 0.35 * smooth(24.3, 24.6, t) + 0.12 * smooth(22.6, 24.4, t))
    def emit(s, ps, t, dt):
        if t > 20.8: snow(ps, (0, 0, 0), 50, 7, 62)
    def sounds(s, A):
        A.bells(21.0, 29.8, 0.05)
        for i in range(12): A.tone(22.6 + i*0.15, 523.3 * 2 ** (i / 6), 1.2, 0.07, decay=3)
        A.chime(24.4, 0.2, (784.0, 987.8, 1174.7, 1568.0), 0.1)

# =====================================================================  2. Volcano
class Volcano(Scene):
    name = "volcano"; word = "VOLCANO!"; seed = 5; az_end = -32; el_end = 14; T_TEXT = 23.6
    music = (220.0, 261.6, 329.6, 440.0, 329.6, 261.6, 196.0, 246.9, 293.7, 392.0, 293.7, 246.9)
    emcol = ((1, 0.45, 0.08, 1), (0, 0, 0, 0), (1, 0.42, 0.06, 1), (0, 0, 0, 0))
    follow_k = 1.0
    @staticmethod
    def r(y): return 21 - 15 * (y / 26) ** 0.85
    def build(s):
        rng = s.rng
        ci = lambda y: 0 if y < 22 else 2.5 + (y - 21) * 0.75
        for y in range(0, 27):
            rr = s.r(y)
            for x in range(-22, 23):
                for z in range(-22, 23):
                    d = hyp(x, z)
                    if d > rr or (y >= 22 and d < ci(y)): continue
                    if y <= 2 and d > rr - 2.5: col = GREEN
                    elif y >= 19: col = DROCK
                    else: col = DROCK if rng.random() < 0.2 else ROCK
                    s.put(x, y, z, col)
        for x in range(-4, 5):
            for z in range(-4, 5):
                if hyp(x, z) < 3.3: s.put(x, 22, z, LAVA, 0, 1)
        for k, a0 in enumerate((0.6, 2.4, 4.3)):
            for y in range(25, 0, -1):
                a = a0 + 0.25 * math.sin(y * 0.4 + k); rr = s.r(y) + 0.3
                for w in (-1, 0, 1):
                    aa = a + w * 0.9 / rr
                    s.put(round(rr*math.cos(aa)), y, round(rr*math.sin(aa)), DROCK, 0, 3)
    def terrain(s, x, z):
        d = np.hypot(x, z)
        return np.where(d < 21, 26 * np.clip((21 - d) / 15, 0, 1) ** (1 / 0.85), 0.0)
    def groups(s, t):
        a = 0.25 * smooth(20.5, 22.8, t) * (1 - 0.6 * smooth(26, 30, t))
        return {0: T((a*math.sin(t*53), 0, a*math.cos(t*47)))}
    def night(s, t): return 0.55 * smooth(20.5, 23, t)
    def emk(s, t): return (0.6 + 0.6 * smooth(22.5, 23, t), 0, 1.0, 0)
    def gate(s, t): return ((27 - (t - 23) / 4 * 28) if t > 23 else 100.0, -1.0)
    def light(s, t):
        k = 0.25 * smooth(20.5, 22.8, t) + 0.9 * smooth(22.6, 23.0, t) * (0.85 + 0.15*math.sin(t*30))
        return ((0, 25, 0), (1, 0.45, 0.12), k)
    def follow(s, t): return np.array([0, 12 * smooth(22.5, 25, t), 0])
    def cam_extra(s, t): return (30 * smooth(22.5, 25, t), 3 * smooth(22.5, 25, t), 0)
    def emit(s, ps, t, dt):
        ps.terrain = s.terrain
        rng = ps.rng
        if t > 20.5:
            n = int(3 + 6 * smooth(22.6, 23, t))
            smoke(ps, (0, 25, 0), n, spread=2, vel=(0, 10, 0), col=(0.38, 0.36, 0.36), col1=(0.55, 0.53, 0.52),
                  size=(1.5, 2.5), grow=3.5, life=(4, 6), drag=0.6, g=-1)
        if t > 22.7:
            n = 22 + (150 if abs(t - 22.75) < dt or abs(t - 25.5) < dt else 0)
            a = rng.uniform(0, 2*math.pi, n); h = rng.uniform(2, 11, n)
            ps.emit(n, np.c_[rng.normal(0, 1.2, n), np.full(n, 24.0), rng.normal(0, 1.2, n)],
                    np.c_[h*np.cos(a), rng.uniform(26, 48, n), h*np.sin(a)], 5.0, (1, 0.85, 0.35), (0.9, 0.22, 0.04),
                    em=1, g=26, s0=rng.uniform(1.0, 1.8, n), s1=0.8, mode=3)
    def sounds(s, A):
        A.rumble(20.4, 30, 0.75, attack=2.5); A.boom(22.75, 1.0); A.boom(25.5, 0.8)
        A.crackle(22.75, 30, 0.3, 0.006)

# =====================================================================  3. Sports car
class SportsCar(Scene):
    name = "car"; word = "SPORTS CAR!"; seed = 7; az_end = -35; el_end = 13; T_TEXT = 24.0; D_scale = 1.55
    music = (329.6, 415.3, 493.9, 659.3, 493.9, 415.3, 293.7, 370.0, 440.0, 587.3, 440.0, 370.0)
    emcol = ((1, 0.95, 0.75, 1), (0, 0, 0, 0), (0, 0, 0, 0), (1, 0.15, 0.1, 1))
    follow_k = 0.6
    WHEELS = [(10, 1), (10, -1), (-11, 1), (-11, -1)]
    def build(s):
        for x in range(-17, 18):
            top = 6 if x <= 8 else int(round(6 - (x - 8) * 0.3))
            for y in range(2, top + 1):
                for z in range(-6, 7):
                    if abs(z) == 6 and (x <= -16 or x >= 16): continue
                    if any(hyp(x - wx, y - 3.5) <= 4.4 for wx in (10, -11)) and abs(z) >= 4: continue
                    col = DARK if y == 2 else (WHITE if abs(z) <= 1 and y == top else RED)
                    s.put(x, y, z, col, 1)
        rows = {7: (-9, 7, 6), 8: (-8, 6, 6), 9: (-7, 4, 5), 10: (-6, 3, 5)}
        for y, (x0, x1, zm) in rows.items():
            for x in range(x0, x1 + 1):
                for z in range(-zm, zm + 1):
                    col = GLASS
                    if y == 10: col = WHITE if abs(z) <= 1 else RED
                    if x == x0 and y < 10: col = RED
                    if abs(z) == zm and x == -1 and y < 10: col = RED
                    s.put(x, y, z, col, 1)
        for x in range(-17, -14):
            for z in range(-6, 7): s.put(x, 8, z, DARK, 1)
        for z in (-4, 4): s.put(-16, 7, z, DARK, 1)
        for z in (-5, -4, -3, 3, 4, 5): s.put(17, 3, z, LGREY, 1, 1)
        for z in (-5, -4, -3, 3, 4, 5):
            for y in (5, 6): s.put(-17, y, z, RED, 1, 4)
        for z in range(-2, 3): s.put(17, 2, z, DARK, 1)
        for z in (-3, 3): s.put(-18, 2, z, GREY, 1)
        for i, (wx, sg) in enumerate(s.WHEELS):
            for dx in range(-4, 5):
                for dy in range(-4, 5):
                    rr = hyp(dx, dy)
                    if rr > 3.7: continue
                    col = DARK if rr > 2.3 else (LGREY if (dx == 0 or dy == 0 or rr < 1) else GREY)
                    for z in (7, 8): s.put(wx + dx, 3 + dy, z * sg, col, 2 + i)
    A_TOT = 2 * math.pi * 1.25
    def body(s, t):
        u = ramp(23.0, 26.4, t); e = u*u*(3-2*u)
        ang = s.A_TOT * e
        G = about((8, 0, 0), Ry(ang))
        if t > 26.4:
            d = t - 26.4; dist = 3*d*d + 2*d**3
            a = s.A_TOT
            G = T(np.array([math.cos(a), 0, -math.sin(a)]) * dist) @ G
        if 21.3 < t < 23.0:
            G = T((0, 0.08*math.sin(t*90), 0)) @ G
        return G
    def groups(s, t):
        G = s.body(t); w = spin_angle(t, 22.9, 23.5, 25)
        out = {1: G}
        for i, (wx, sg) in enumerate(s.WHEELS):
            out[2 + i] = G @ about((wx, 3.5, 0), Rz(-w))
        return out
    def follow(s, t): return wpos(s.body(t), (0, 0, 0)) * np.array([1, 0, 1])
    def night(s, t): return 0.35 * smooth(20.5, 22.5, t)
    def emk(s, t):
        on = smooth(20.8, 20.95, t) * (0.3 if 21.0 < t < 21.12 else 1)
        return (on, 0, 0, on)
    def emit(s, ps, t, dt):
        G = s.body(t)
        if 21.3 < t < 23.0 and int(t * 30) % 4 == 0:
            for z in (-3, 3):
                smoke(ps, wpos(G, (-18.5, 2.5, z)), 3, 0.3, vel=(-6, 2, 0), col=(0.7, 0.7, 0.72), col1=(0.85, 0.85, 0.85),
                      size=(0.6, 1.0), grow=2.5, life=(1, 1.8), drag=1.5, g=-1)
        if 23.0 < t < 27.5:
            k = 1.0 if t < 26.4 else max(0, 1 - (t - 26.4) / 1.1)
            for z in (-7.5, 7.5):
                smoke(ps, wpos(G, (-11, 1, z)), int(4*k), 0.8, vel=(0, 3, 0), size=(1.0, 1.8), grow=2.6,
                      life=(1.8, 3.0), drag=1.5, g=-1.5)
    def sounds(s, A):
        A.engine(20.9, 21.6, 55, 60, 0.16, attack=0.2, release=0.05)
        A.engine(21.6, 22.1, 60, 170, 0.2, attack=0.05, release=0.05)
        A.engine(22.1, 22.6, 170, 70, 0.18, attack=0.05, release=0.05)
        A.engine(22.6, 23.0, 70, 160, 0.2, attack=0.05, release=0.05)
        A.engine(23.0, 26.4, 160, 195, 0.2, attack=0.05, release=0.05, wobble=0.03)
        A.engine(26.4, 30.0, 140, 280, 0.22, attack=0.05, release=0.8)
        A.hiss(23.0, 26.6, 0.22, k=2)

# =====================================================================  4. Helicopter
class Heli(Scene):
    name = "heli"; word = "HELICOPTER!"; seed = 9; az_end = -30; el_end = 12; T_TEXT = 24.0
    music = (293.7, 370.0, 440.0, 587.3, 440.0, 370.0, 329.6, 415.3, 493.9, 659.3, 493.9, 415.3)
    follow_k = 0.75
    P_ROT = (0, 16.5, 0); P_TAIL = (-24, 13.5, 2)
    def build(s):
        for x in range(-14, 15):
            for z in range(-14, 15):
                d = hyp(x, z)
                if d > 14.2: continue
                col = YEL if 10 <= d <= 11.2 else ASPH
                if (abs(x) in (3, 4) and abs(z) <= 5) or (z in (-1, 0) and abs(x) <= 4): col = WHITE
                s.put(x, 0, z, col)
        for x in range(-9, 9):
            for z in (-5, 5): s.put(x, 1, z, GREY, 1)
        for z in (-5, 5): s.put(9, 2, z, GREY, 1)
        for x in (-5, 4):
            for z in (-5, 5):
                for y in (2, 3): s.put(x, y, z, GREY, 1)
            for z in range(-5, 6): s.put(x, 4, z, GREY, 1)
        for x in range(-9, 10):
            for y in range(4, 14):
                for z in range(-6, 7):
                    if (x/9)**2 + ((y-8.5)/4.8)**2 + (z/5.2)**2 > 1: continue
                    col = GLASS if (x >= 4 and y >= 8) else (WHITE if y == 7 else RED)
                    s.put(x, y, z, col, 1)
        for x in range(-24, -9):
            rr = 2.2 - (-x - 10) * 0.08
            for y in range(6, 13):
                for z in range(-3, 4):
                    if hyp(y - 9.5, z) <= rr: s.put(x, y, z, WHITE if x <= -21 else RED, 1)
        for x in range(-26, -21):
            for y in range(9, 17):
                if (x + 26) <= (16 - y) * 0.6 + 1: s.put(x, y, 0, RED, 1)
        for z in range(-3, 4): s.put(-22, 10, z, RED, 1)
        for y in (14, 15): s.put(0, y, 0, GREY, 1)
        for x in range(-1, 2):
            for z in range(-1, 2): s.put(x, 16, z, GREY, 2)
        for k in range(2, 18):
            col = YEL if k >= 16 else DARK
            for w in (0, 1):
                s.put(k, 16, w, col, 2); s.put(-k, 16, -w, col, 2); s.put(-w, 16, k, col, 2); s.put(w, 16, -k, col, 2)
        s.put(-24, 13, 2, GREY, 3)
        for k in range(1, 5):
            for (dx, dy) in ((k, 0), (-k, 0), (0, k), (0, -k)): s.put(-24 + dx, 13 + dy, 2, DARK, 3)
    def body(s, t):
        y = 0.0
        if t > 23.6: y = 14 * smooth(23.6, 25.6, t)
        G = T((0, y, 0)) @ about((0, 9, 0), Rx(0.03 * math.sin(t*2) * smooth(23.6, 24.5, t)))
        if t > 25.4:
            d = t - 25.4
            pitch = -0.28 * smooth(25.4, 26.4, t)
            G = T((2.0*d*d + 0.3*d**3, 1.2*d*d, 0)) @ G @ about((0, 9, 0), Rz(pitch))
        return G
    def groups(s, t):
        G = s.body(t)
        return {1: G, 2: G @ about(s.P_ROT, Ry(spin_angle(t, 20.5, 23.0, 16))),
                3: G @ about(s.P_TAIL, Rz(spin_angle(t, 20.5, 23.0, 30)))}
    def follow(s, t): return wpos(s.body(t), (0, 0, 0))
    def emit(s, ps, t, dt):
        if 21.3 < t < 28:
            y = wpos(s.body(t), (0, 0, 0))[1]
            n = int(12 * ramp(21.3, 23.0, t) * max(0, 1 - y / 26))
            dust(ps, (0, 0.5, 0), n, speed=(14, 28))
    def sounds(s, A):
        A.rumble(20.5, 30, 0.6, attack=2.5, release=1.0, k=30)
        A.hiss(21.0, 30, 0.10, k=6, attack=2.0)
        A.engine(20.5, 30, 160, 420, 0.05, attack=2.0, release=1.0)

# =====================================================================  5. Windmill
class Windmill(Scene):
    name = "windmill"; word = "WINDMILL!"; seed = 11; az_end = -25; el_end = 10; T_TEXT = 23.6; D_scale = 1.35
    music = (392.0, 493.9, 587.3, 523.3, 659.3, 784.0, 440.0, 523.3, 659.3, 392.0, 493.9, 587.3)
    music_step = 0.28
    emcol = ((1, 0.8, 0.35, 1), (0, 0, 0, 0), (0, 0, 0, 0), (0, 0, 0, 0))
    P = (0, 27.5, 10)
    def build(s):
        for x in range(-18, 19):
            for z in range(-18, 19):
                if hyp(x, z) <= 18.2: s.put(x, 0, z, LBROWN if (abs(x) <= 1 and z >= 6) else GREEN)
        cols = [RED, YEL, PINK, PURPLE]
        for i, zz in enumerate((9, 11, 13, 15)):
            for zs in (zz, -zz):
                for x in range(-16, 17, 2):
                    if abs(x) <= 2 and zs > 0: continue
                    if hyp(x, zs) > 17: continue
                    s.put(x, 1, zs, DGREEN); s.put(x, 2, zs, cols[i])
        octd = lambda x, z: max(abs(x), abs(z), (abs(x) + abs(z)) * 0.7071)
        for y in range(1, 25):
            rr = 7.2 - y * 0.08
            for x in range(-9, 10):
                for z in range(-9, 10):
                    d = octd(x, z)
                    if y == 5 and d <= rr + 1.2: s.put(x, y, z, LBROWN); continue
                    if d > rr: continue
                    col = STONE if y <= 4 else BEIGE; em = 0
                    outer = d > rr - 1.1
                    if outer and y in (9, 10, 11, 16, 17, 18) and ((z > 0 and abs(x) <= 1) or (abs(x) > 3 and abs(z) <= 1)):
                        col, em = DARK, 1
                    if outer and z > 0 and abs(x) <= 1 and y <= 4: col = BROWN
                    s.put(x, y, z, col, 0, em)
        for y in range(25, 33):
            rr = 7.8 * (1 - (y - 25) / 8.5)
            for x in range(-8, 9):
                for z in range(-8, 9):
                    if octd(x, z) <= rr: s.put(x, y, z, DRED)
        for z in range(6, 10): s.put(0, 27, z, GREY)
        for x in range(-21, 22):
            for y in range(6, 49):
                dx, dy = x, y - 27
                r = hyp(dx, dy)
                if r > 21: continue
                if r <= 1.5: s.put(x, y, 10, GREY, 1); continue
                for k in range(4):
                    ph = math.pi/4 + k*math.pi/2
                    u = dx*math.cos(ph) + dy*math.sin(ph); v = -dx*math.sin(ph) + dy*math.cos(ph)
                    if 0 < u <= 21 and abs(v) <= 0.55: s.put(x, y, 10, BROWN, 1)
                    elif 5 <= u <= 20 and 0.55 < v <= 4.6:
                        s.put(x, y, 10, BROWN if (round(u) % 3 == 0 or v > 4.0) else WHITE, 1)
    def groups(s, t): return {1: about(s.P, Rz(-spin_angle(t, 20.5, 24, 1.8)))}
    def night(s, t): return 0.5 * smooth(20.5, 23.5, t)
    def emk(s, t): return (smooth(22.0, 22.6, t), 0, 0, 0)
    def emit(s, ps, t, dt):
        if t > 20.5:
            rng = ps.rng; n = 5
            pc = np.array([PINK, RED, YEL, WHITE, GREEN])[rng.integers(0, 5, n)]
            ps.emit(n, np.c_[rng.uniform(-60, -35, n), rng.uniform(2, 34, n), rng.uniform(-25, 25, n)],
                    np.c_[rng.uniform(12, 20, n), rng.uniform(-1, 1.5, n), rng.uniform(-2, 2, n)], 6.0, pc, pc,
                    em=0, s0=0.55, s1=0.45)
    def sounds(s, A):
        A.rumble(20.3, 30, 0.25, attack=2, k=40); A.hiss(20.3, 30, 0.08, k=8, attack=2)
        tc = 22.0
        while tc < 29.5: A.sweep(tc, tc + 0.45, A.rng.uniform(130, 170), 95, 0.05); tc += A.rng.uniform(1.4, 3.2)

# =====================================================================  6. Hot-air balloon
class Balloon(Scene):
    name = "balloon"; word = "HOT AIR BALLOON!"; seed = 13; az_end = -30; el_end = 10; T_TEXT = 23.6; D_scale = 1.12
    music = (349.2, 440.0, 523.3, 698.5, 523.3, 440.0, 392.0, 466.2, 587.3, 784.0, 587.3, 466.2)
    follow_k = 0.85
    BURNS = [(20.6, 21.4), (21.9, 22.7), (23.0, 24.4), (25.0, 26.0), (26.8, 27.8), (28.5, 29.5)]
    def build(s):
        rng = s.rng
        for x in range(-12, 13):
            for z in range(-12, 13):
                d = hyp(x, z)
                if d <= 12.2: s.put(x, 0, z, LBROWN if d <= 4.5 else GREEN)
        for x in range(-3, 4):
            for z in range(-3, 4):
                for y in range(1, 6):
                    s.put(x, y, z, BROWN if (y == 5 or (x + y + z) % 2 == 0) else LBROWN, 1)
        for (cx, cz) in ((-3, -3), (-3, 3), (3, -3), (3, 3)):
            for y in range(6, 9): s.put(cx, y, cz, GREY, 1)
            for i in range(9):
                u = i / 8
                s.put(round(cx + (cx*5/3 - cx)*u), round(8 + 6*u), round(cz + (cz*5/3 - cz)*u), BROWN, 1)
        for x in range(-1, 2):
            for z in range(-1, 2):
                for y in (9, 10): s.put(x, y, z, DARK if y == 9 else GREY, 1)
        rain = [RED, ORANGE, YEL, GREEN, BLUE, PURPLE]
        for y in range(14, 42):
            rr = 3.5 + 9 * ((y - 14) / 15) ** 0.75 if y <= 29 else math.sqrt(max(0, 12.5**2 - (y - 29)**2))
            for x in range(-13, 14):
                for z in range(-13, 14):
                    d = hyp(x, z)
                    if d > rr: continue
                    a = math.atan2(z, x); sec = int((a + math.pi) / (2*math.pi) * 12) % 6
                    col = rain[sec]
                    if y in (27, 28): col = WHITE
                    if y <= 15: col = DARK
                    if y >= 40: col = WHITE
                    s.put(x, y, z, col, 1)
        for (cx, cy, cz) in ((22, 62, -14), (-26, 76, 4), (12, 92, 14), (-14, 106, -16), (28, 112, 2), (-30, 50, -20)):
            for x in range(-10, 11):
                for y in range(-4, 5):
                    for z in range(-7, 8):
                        f = (x/9.5)**2 + (y/3.6)**2 + (z/6.5)**2
                        if f <= 1 - 0.18*rng.random(): s.put(cx+x, cy+y, cz+z, SNOW, 7, 0, True)
    def body(s, t):
        d = t - 22.8
        if d <= 0: return np.eye(4)
        y = 6.5 * d ** 1.4
        return T((1.0*d, y, 0)) @ about((0, 1, 0), Rz(0.04 * math.sin(1.3*t)))
    def groups(s, t): return {1: s.body(t)}
    def follow(s, t): return wpos(s.body(t), (0, 0, 0))
    def cam_extra(s, t): return (0, -8 * smooth(23, 28, t), 0)
    def burning(s, t): return any(a <= t <= b for a, b in s.BURNS)
    def light(s, t): return (wpos(s.body(t), (0, 12, 0)), (1, 0.6, 0.25), 0.7 if s.burning(t) else 0.0)
    def emit(s, ps, t, dt):
        if s.burning(t):
            flame(ps, wpos(s.body(t), (0, 11, 0)), 18, radius=0.8, down=False, speed=(14, 22), life=(0.25, 0.5), size=(0.7, 1.2))
    def sounds(s, A):
        for a, b in s.BURNS:
            A.hiss(a, b, 0.32, k=5, attack=0.08, release=0.15); A.rumble(a, b, 0.25, attack=0.1, release=0.2, k=40)
        A.hiss(24, 30, 0.07, k=10, attack=3)

# =====================================================================  7. Castle + fireworks
class Castle(Scene):
    name = "castle"; word = "CASTLE!"; seed = 15; az_end = -30; el_end = 14; T_TEXT = 23.2
    music = (261.6, 392.0, 523.3, 392.0, 349.2, 440.0, 523.3, 440.0, 392.0, 493.9, 587.3, 784.0)
    emcol = ((0, 0, 0, 0), (0, 0, 0, 0), (1, 0.75, 0.3, 1), (0, 0, 0, 0))
    follow_k = 1.0
    def __init__(s):
        super().__init__()
        r = np.random.default_rng(99); s.fw = []
        tc = 23.0
        cols = [(1, 0.3, 0.3), (0.3, 0.6, 1), (1, 0.85, 0.2), (0.4, 1, 0.5), (1, 0.4, 0.9), (1, 1, 1)]
        while tc < 29.3:
            apex = np.array([r.uniform(-26, 26), r.uniform(44, 68), r.uniform(-22, 8)])
            s.fw.append((tc - 0.7, tc, apex, np.array(cols[r.integers(len(cols))]))); tc += r.uniform(0.3, 0.7)
    def build(s):
        rng = s.rng
        for x in range(-27, 28):
            for z in range(-27, 28):
                if hyp(x, z) <= 27.2: s.put(x, 0, z, LBROWN if (abs(x) <= 2 and z >= 15) else GREEN)
        st = lambda: DSTONE if rng.random() < 0.15 else STONE
        for x in range(-14, 15):
            for z in range(-14, 15):
                if not (abs(x) >= 13 or abs(z) >= 13): continue
                for y in range(1, 10):
                    if z >= 13 and abs(x) <= 2 and y <= 6:
                        if z == 13: s.put(x, y, z, BROWN)
                        continue
                    s.put(x, y, z, DSTONE if (z >= 13 and abs(x) <= 2 and y == 7) else st())
                if (abs(x) == 14 or abs(z) == 14) and (x + z) % 2 == 0: s.put(x, 10, z, st())
        for cx in (-14, 14):
            for cz in (-14, 14):
                for x in range(-5, 6):
                    for z in range(-5, 6):
                        d = hyp(x, z)
                        for y in range(1, 16):
                            if d <= 4.2:
                                win = y in (8, 9) and d > 3.2 and ((x*np.sign(cx) > 2.5 and abs(z) <= 0) or (z*np.sign(cz) > 2.5 and abs(x) <= 0))
                                s.put(cx+x, y, cz+z, DARK if win else st(), 0, 3 if win else 0)
                        if 3.2 <= d <= 4.2 and (x + z) % 2 == 0: s.put(cx+x, 16, cz+z, st())
                        for y in range(16, 26):
                            if d <= 4.8 * (1 - (y - 16) / 10): s.put(cx+x, y, cz+z, BLUE)
                for y in range(26, 29): s.put(cx, y, cz, DARK)
                for x in range(1, 4):
                    for y in (27, 28): s.put(cx + x, y, cz, RED)
        for x in range(-6, 7):
            for z in range(-6, 7):
                for y in range(1, 20):
                    face = abs(x) == 6 or abs(z) == 6
                    along = z if abs(x) == 6 else x
                    win = face and along in (-3, 0, 3) and y in (6, 7, 12, 13, 16, 17) and not (abs(x) == 6 and abs(z) == 6)
                    s.put(x, y, z, DARK if win else BEIGE, 0, 3 if win else 0)
                if (abs(x) == 6 or abs(z) == 6) and (x + z) % 2 == 0: s.put(x, 20, z, BEIGE)
        for y in range(21, 28):
            half = 5.5 - (y - 21) * 0.8
            for x in range(-6, 7):
                for z in range(-6, 7):
                    if abs(x) <= half and abs(z) <= half: s.put(x, y, z, RED)
    def night(s, t): return 0.92 * smooth(20.5, 22.3, t)
    def gate(s, t): return ((t - 21.8) / 1.6 * 30 if t > 21.8 else -1.0, 1.0)
    def emk(s, t): return (0, 0, 1.0, 0)
    def follow(s, t): return np.array([0, 14 * smooth(22, 24, t), 0])
    def cam_extra(s, t): return (12 * smooth(22, 24, t), -4 * smooth(22, 24, t), 0)
    def light(s, t):
        best = None
        for (tl, ta, ap, c) in s.fw:
            if ta <= t < ta + 1.5: best = (ap, c, 1.4 * math.exp(-(t - ta) * 2.5))
        return best if best else ((0, 0, 0), (1, 1, 1), 0.0)
    def emit(s, ps, t, dt):
        rng = ps.rng
        for (tl, ta, ap, c) in s.fw:
            if tl <= t < ta:
                u = (t - tl) / (ta - tl); p = np.array([ap[0], 3, ap[2]]) * (1 - u) + ap * u
                ps.emit(3, p + rng.normal(0, 0.2, (3, 3)), rng.normal(0, 1, (3, 3)), 0.5, (1, 0.85, 0.5), (1, 0.4, 0.1),
                        em=1, g=3, s0=0.6, s1=0.2)
            if t <= ta < t + dt: burst(ps, ap, c, 240, speed=(16, 26))
    def sounds(s, A):
        for (tl, ta, ap, c) in s.fw:
            A.sweep(tl, ta, 900, 1700, 0.025); A.boom(ta, 0.55 + 0.3*A.rng.random()); A.crackle(ta + 0.2, ta + 1.6, 0.18)
        A.chime(s.T_TEXT, 0.2, (392.0, 523.3, 659.3, 784.0), 0.12)

# =====================================================================  8. Airplane
class Plane(Scene):
    name = "plane"; word = "AIRPLANE!"; seed = 17; az_end = -30; el_end = 10; T_TEXT = 23.4
    music = (440.0, 554.4, 659.3, 880.0, 659.3, 554.4, 392.0, 493.9, 587.3, 784.0, 587.3, 493.9)
    follow_k = 0.65; pile_R = 42; D_scale = 0.36
    def build(s):
        for x in range(-25, 71):
            for z in range(-7, 8):
                col = ASPH
                if (z == 0 and x % 6 < 3) or abs(z) == 6: col = WHITE
                if -25 <= x <= -22 and z % 2 == 1: col = WHITE
                s.put(x, 0, z, col)
        def rr(x):
            if x > 9: return 3.2 - (x - 9) * 0.35
            if x < -4: return 1.2 + (x + 16) / 12 * 2.0
            return 3.2
        for x in range(-16, 15):
            r = rr(x)
            for y in range(3, 12):
                for z in range(-4, 5):
                    d = hyp(y - 7, z)
                    if d <= r:
                        col = WHITE if y >= 7 else BLUE
                        if y == 7 and d > r - 1: col = RED
                        s.put(x, y, z, col, 1)
                    elif 1 <= x <= 6 and y >= 9 and abs(z) <= 2 and d <= r + 1.8:
                        s.put(x, y, z, GLASS, 1)
        for y in range(6, 9):
            for z in range(-2, 3):
                if hyp(y - 7, z) <= 1.5: s.put(15, y, z, RED, 1)
        s.put(16, 7, 0, RED, 1)
        for z in range(-18, 19):
            x0, x1 = (-2, 2) if abs(z) > 12 else (-3, 3)
            for x in range(x0, x1 + 1):
                for y in (5, 6): s.put(x, y, z, RED if abs(z) >= 17 else YEL, 1)
        for x in range(-16, -11):
            for z in range(-7, 8): s.put(x, 8, z, YEL, 1)
            for y in range(9, 16):
                if (x + 16) <= (15 - y) * 0.5 + 1: s.put(x, y, 0, RED, 1)
        for z in (-4, 4):
            for y in (2, 3, 4): s.put(2, y, z, GREY, 1)
            for x in (2, 3):
                for y in (0, 1): s.put(x, y, z, DARK, 1)
        for y in (2, 3): s.put(-14, y, 0, DARK, 1)
        s.put(17, 7, 0, GREY, 2)
        for k in range(1, 7):
            col = YEL if k >= 5 else DARK
            for (dy, dz) in ((k, 0), (-k, 0), (0, k), (0, -k)): s.put(17, 7 + dy, dz, col, 2)
    def body(s, t):
        d = max(0.0, t - 21.8); x = 2.2 * d * d
        pitch = 0.32 * smooth(24.2, 25.2, t)
        dy = 2.5 * max(0.0, t - 24.6) ** 2
        return T((x, dy, 0)) @ about((2.5, 0.5, 0), Rz(pitch))
    def groups(s, t):
        G = s.body(t)
        return {1: G, 2: G @ about((17, 7.5, 0), Rx(spin_angle(t, 20.5, 22, 30)))}
    def follow(s, t): return wpos(s.body(t), (0, 0, 0))
    def emit(s, ps, t, dt):
        G = s.body(t)
        if t > 25.0:
            smoke(ps, wpos(G, (-17, 7, 0)), 3, 0.4, vel=(0, 0, 0), size=(0.8, 1.3), grow=2.5, life=(2, 3.5), drag=0.5, g=-0.5)
        if 22.3 < t < 24.8:
            for z in (-4, 4): dust(ps, wpos(G, (0, 0.5, z)), 2, speed=(3, 8), size=(0.6, 1.2))
    def sounds(s, A):
        A.engine(20.5, 21.8, 30, 70, 0.16, attack=1.0, release=0.05)
        A.engine(21.8, 30.0, 70, 135, 0.2, attack=0.05, release=1.5)
        A.hiss(24, 30, 0.08, k=10, attack=2)

# =====================================================================  9. Robot
class Robot(Scene):
    name = "robot"; word = "ROBOT!"; seed = 19; az_end = -28; el_end = 11; T_TEXT = 23.8; D_scale = 1.1
    music = (261.6, 311.1, 392.0, 523.3, 392.0, 311.1, 233.1, 293.7, 349.2, 466.2, 349.2, 293.7)
    emcol = ((0.4, 1, 1, 1), (0, 0, 0, 0), (0, 0, 0, 0), (1, 0.2, 0.2, 1))
    PL, PR, PH = (-9, 22.5, 0), (9, 22.5, 0), (0, 28, 0)
    HOPS = [(26.0, 26.8), (27.1, 27.9)]
    def build(s):
        for x in range(-12, 13):
            for z in range(-12, 13):
                d = hyp(x, z)
                if d > 12.2: continue
                col = (YEL if (int(math.atan2(z, x) * 6) % 2 == 0) else DARK) if d >= 10.8 else GREY
                s.put(x, 0, z, col)
        for sg in (-1, 1):
            for x in range(2, 8):
                for z in range(-3, 5):
                    for y in (1, 2): s.put(sg*x, y, z, DARK, 1)
            for x in range(3, 7):
                for z in range(-2, 3):
                    for y in range(3, 13): s.put(sg*x, y, z, DARK if y in (7, 8) else GREY, 1)
        s.box(-6, 6, 13, 14, -3, 3, DARK, 1)
        s.box(-7, 7, 15, 26, -4, 4, BLUE, 1)
        lc = [RED, YEL, GREEN, CYAN]; i = 0
        for x in range(-4, 5):
            for y in range(17, 24):
                if x % 2 == 0 and y % 2 == 1: s.put(x, y, 4, lc[i % 4], 1, 2); i += 1
                else: s.put(x, y, 4, DARK, 1)
        for sg in (-1, 1): s.box(min(sg*8, sg*10), max(sg*8, sg*10), 23, 26, -3, 3, GREY, 1)
        s.box(-1, 1, 27, 27, -1, 1, DARK, 1)
        s.box(-5, 5, 28, 35, -4, 4, LGREY, 4)
        for x in range(-4, 5):
            for y in range(30, 34): s.put(x, y, 4, DARK, 4)
        for x in (-3, -2, 2, 3):
            for y in (31, 32): s.put(x, y, 4, CYAN, 4, 1)
        for x in (-2, 0, 2): s.put(x, 29, 4, DARK, 4)
        for sg in (-1, 1): s.box(min(sg*6, sg*6), max(sg*6, sg*6), 30, 33, -1, 1, GREY, 4)
        for y in (36, 37, 38): s.put(0, y, 0, DARK, 4)
        s.put(0, 39, 0, RED, 4, 4)
        for sg, g in ((-1, 2), (1, 3)):
            for x in range(8, 11):
                for z in range(-2, 3):
                    for y in range(14, 23): s.put(sg*x, y, z, DARK if y == 18 else GREY, g)
                    for y in range(11, 14):
                        if not (z == 0 and y <= 12): s.put(sg*x, y, z, DARK, g)
    def hop(s, t):
        for a, b in s.HOPS:
            if a <= t <= b: return 7 * math.sin(math.pi * (t - a) / (b - a)), 1.0
        return 0.0, 0.0
    def groups(s, t):
        h, inair = s.hop(t)
        GB = T((0, h, 0))
        hy = -0.45 * smooth(22.4, 23.0, t)
        wave = 0.35 * math.sin((t - 23.7) * 9) if 23.7 < t < 25.2 else 0.0
        rr = 2.5 * smooth(23.2, 23.7, t) - 2.5 * smooth(25.2, 25.7, t) + wave
        vic = 2.9 * smooth(28.2, 28.7, t)
        jump_arms = 0.9 * inair
        return {1: GB, 4: GB @ about(s.PH, Ry(hy)),
                3: GB @ about(s.PR, Rz(max(rr, vic) + jump_arms)),
                2: GB @ about(s.PL, Rz(-(vic + jump_arms)))}
    def gate(s, t): return ((16 + (t - 20.6) / 1.2 * 8) if t > 20.6 else -1.0, 1.0)
    def emk(s, t):
        eyes = smooth(21.9, 22.0, t) * (0.0 if 22.15 < t < 22.3 else 1.0)
        ant = (1.0 if math.sin(t * 6) > 0 else 0.15) if t > 21.0 else 0.0
        return (eyes, 1.0, 0, ant)
    def night(s, t): return 0.3 * smooth(20.5, 22, t)
    def light(s, t):
        h, _ = s.hop(t)
        return ((0, 31.5 + h, 7), (0.4, 1, 1), 0.12 * smooth(21.9, 22.0, t))
    def cam_extra(s, t):
        j = sum(0.8 * math.exp(-(t - b) * 8) * math.sin(t * 60) for a, b in s.HOPS if t > b)
        return (0, j * 0.5, j)
    def emit(s, ps, t, dt):
        for a, b in s.HOPS:
            if t <= b < t + dt: dust(ps, (0, 0.5, 0), 90, speed=(10, 22))
    def sounds(s, A):
        A.sweep(20.6, 21.8, 200, 900, 0.08)
        for tb, f in ((21.9, 880), (22.05, 1320), (22.35, 1760)): A.beep(tb, f)
        A.sweep(22.4, 22.9, 300, 420, 0.04); A.sweep(23.2, 23.7, 300, 520, 0.05)
        for k in range(5): A.sweep(23.7 + k*0.3, 23.85 + k*0.3, 450, 380, 0.03)
        for a, b in s.HOPS: A.sweep(a - 0.1, a + 0.1, 200, 600, 0.05); A.thud(b, 0.9)
        A.sweep(28.2, 28.7, 300, 600, 0.05); A.chime(28.7, 0.16, (523.3, 659.3, 784.0, 1046.5), 0.07)

SCENES = {c.name: c for c in (XmasTree, Volcano, SportsCar, Heli, Windmill, Balloon, Castle, Plane, Robot)}

if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser(); ap.add_argument("scene"); ap.add_argument("--out"); ap.add_argument("--frames"); ap.add_argument("--stills")
    a = ap.parse_args()
    fr = list(map(int, a.frames.split(","))) if a.frames else None
    run(SCENES[a.scene](), a.out, fr, a.stills)
