"""Vidéo éducative : comment une fusée revient se poser (Falcon 9, 1er étage)."""
import argparse, json, math, os, subprocess, tempfile, wave
import numpy as np
from edu3d import *
from edu3d import NUM

rng = np.random.default_rng(3)
STARS = rng.normal(size=(260, 3)); STARS /= np.linalg.norm(STARS, axis=1, keepdims=True)
STAR_S = rng.uniform(0.08, 0.22, 260)
SMOKE = rng.uniform(size=(70, 4))


CL = rng.uniform(size=(26, 4))
SP = rng.uniform(size=(60, 4))
FX = {}


def shake(t, amp):
    return np.array([math.sin(t * 61.0) + 0.5 * math.sin(t * 97.0), 0.0,
                     math.sin(t * 73.0 + 1.3) + 0.5 * math.sin(t * 41.0)], "f4") * amp


def plume(tr, M, t, length=1.0, col=(0.85, 0.85, 0.88), alpha=0.5, n=22):
    """Panache de fumée sous les moteurs (repère local de l'étage)."""
    for i in range(n):
        u = i / n
        d = 0.5 + u * 9.0 * length
        j = 0.15 * math.sin(t * 9 + i * 1.7) * u
        c = (M @ np.array([j, 0.1 * math.cos(t * 7 + i), -d, 1.0], "f4"))[:3]
        tr.blob(c, 0.35 + u * 2.2 * length, (*col, alpha * (1 - u) ** 1.3))


def clouds(tr, zc, t, speed, alpha=0.6, spread=20.0):
    """Couches de nuages qui défilent verticalement autour de zc (speed>0 : ils montent)."""
    for k in range(len(CL)):
        z = zc - spread / 2 + ((CL[k, 2] * spread + speed * t) % spread)
        x = (CL[k, 0] - 0.5) * 22; y = 2.0 + CL[k, 1] * 14 - (4.5 if k % 4 == 0 else 0)
        a = alpha * (0.45 if y < 0 else 1.0) * min(1.0, 1.2 - abs(z - zc) / (spread / 2))
        if a <= 0.02: continue
        for b in range(6):
            ox = math.cos(b * 1.9 + k) * (0.8 + CL[k, 3]); oz = math.sin(b * 2.3 + k) * 0.35
            tr.blob((x + ox, y + 0.3 * b, z + oz), 1.1 + 0.5 * ((b + k) % 3), (1, 1, 1, a))


def sparks(tr, M, t, heat, n=60):
    for k in range(n):
        ph = (SP[k, 0] + t * (1.6 + SP[k, 1] * 1.4)) % 1.0
        ang = SP[k, 2] * 6.283
        r = 0.25 + ph * (0.6 + SP[k, 3])
        c = (M @ np.array([math.cos(ang) * r, math.sin(ang) * r, -0.4 + ph * 6.5, 1.0], "f4"))[:3]
        a = heat * (1 - ph)
        tr.quad(c, 0.035, 0.10 + 0.25 * ph, (1.0, 0.7 - 0.3 * ph, 0.25, a))


def earth_glow(tr, k=1.0):
    tr.blob((0, 60, -28), 46, (0.25, 0.55, 1.0, 0.30 * k))


def proj(vp, p):
    q = vp @ np.array([*p, 1.0], "f4")
    if q[3] <= 0: return None
    return ((q[0] / q[3] * 0.5 + 0.5) * W, (1 - (q[1] / q[3] * 0.5 + 0.5)) * H)


def sky_space(k):  # k=0 ciel bleu, 1 espace
    top = lerp((0.06, 0.20, 0.48), (0.002, 0.004, 0.012), k)
    mid = lerp((0.22, 0.45, 0.78), (0.015, 0.03, 0.08), k)
    bot = lerp((0.35, 0.58, 0.86), (0.05, 0.14, 0.32), k)
    return (top, mid, bot)


def kin(t, tb, tz, a, z_rest):
    """Descente : vitesse constante puis freinage uniforme jusqu'à v=0 à tz. Renvoie z, vitesse, frac."""
    v0 = a * (tz - tb)
    if t < tb:
        return z_rest + 0.5 * a * (tz - tb) ** 2 + v0 * (tb - t), v0
    if t < tz:
        return z_rest + 0.5 * a * (tz - t) ** 2, a * (tz - t)
    return z_rest, 0.0


def build(words):
    P = [w["t"] for w in words if w["w"] == "Problème"]
    tw = lambda i: words[i]["t"]
    find = lambda s, after=0.0: next(w["t"] for w in words if w["w"] == s and w["t"] >= after)
    K = dict(P=P, sep=find("séparation"), retourne=find("retourne"), rallume1=find("rallume"),
             demi=find("demi-tour"), en=find("En", P[1]), s70=find("soixante-dix", P[1]), rallume2=find("rallume", P[1]),
             ailerons=find("ailerons"), meme=find("Même"), dernier=find("dernier"), zero=find("zéro"),
             pleine=find("pleine"), barge=find("barge"), jambes=find("Quatre", P[4]), touche=find("touche"),
             outro=find("Tu", P[4]), le=find("Le", P[4]), abo=find("Abonne-toi"),
             end=words[-1]["t"] + words[-1]["d"] + 1.6)
    return K


TITLES = [("Problème 1", ["Il part dans", "le mauvais sens"]), ("Problème 2", ["La rentrée", "le brûle"]),
          ("Problème 3", ["Impossible", "de viser"]), ("Problème 4", ["Pas de", "surplace"]),
          ("Problème 5", ["Plus assez de", "carburant"])]


def frame(t, K, rr):
    P = K["P"]; ob = []; post = []   # post : fonctions overlay(ov, vp)
    sky = sky_space(0); hz = 0.42
    flames_on = 0
    if t < P[0]:  # ---------------------------------------------------------------- intro : décollage
        z = 0.45 * 1.1 * max(0.0, t - 0.6) ** 2
        tilt = 0.25 * ease((t - 3.5) / 3.0)
        M = T(z * math.sin(tilt) * 0.5, 0, z) @ RY(tilt)
        ob += full_rocket(M, t, flame=t > 0.6) + ground() + pad()
        sky = sky_space(0.55 * ease((t - 2.5) / 4.5))
        cz = z + 3.4
        eye = (-5.0 + 2.0 * ease(t / 6.8), -27.0 + 3.0 * ease((t - 2) / 4), max(2.0, cz - 2.0 - 2.0 * ease(t / 3)))
        tgt = (z * math.sin(tilt) * 0.5 + 0.5, 0, max(4.6, cz))
        tr = Tris(eye, tgt)
        if t > 0.6:
            plume(tr, M, t, length=min(1.0, 0.3 + (t - 0.6) * 0.35), alpha=0.45)
            FX["shake"] = 0.10 * clamp01((t - 0.6) / 0.3) * (1 - clamp01((t - 2.5) / 2.0))
            if z < 3: tr.blob((0, 0, 0.15), 3.2, (1.0, 0.6, 0.25, 0.5 * (1 - z / 3)))
        if 3.6 < t < 6.2:  # cône de condensation (passage du mur du son)
            a = 0.45 * clamp01((t - 3.6) / 0.4) * clamp01((6.2 - t) / 0.6)
            for j in range(16):
                ang = j * 0.393
                c = (M @ np.array([math.cos(ang) * 0.32, math.sin(ang) * 0.32, 3.9 + 0.15 * math.sin(j), 1.0], "f4"))[:3]
                tr.blob(c, 0.45, (1, 1, 1, a))
        if t > 2.0:
            clouds(tr, z + 2.0, t, -9.0, alpha=0.55 * clamp01((t - 2.0) / 0.8) * (1 - clamp01((t - 5.5) / 1.0)))
        for k in range(70):  # fumée au pas de tir
            st = 0.6 + SMOKE[k, 0] * 4.0
            if t > st:
                age = t - st; a = math.cos(SMOKE[k, 1] * 6.28)
                c = (a * (0.6 + age * 1.3), math.sin(SMOKE[k, 1] * 6.28) * (0.6 + age), 0.3 + age * 0.25 * SMOKE[k, 2])
                tr.blob(c, 0.8 + age * 0.6, (0.78, 0.78, 0.80, max(0.0, 0.6 - age * 0.1)))
        if 1.0 < t < 5.8:  # cote 70 m
            a = clamp01((t - 1.0) / 0.4) * clamp01((5.8 - t) / 0.4)
            x0 = 1.0
            tr.seg((x0, 0, z), (x0, 0, z + 6.95), 0.04, (1, 1, 1, a))
            for zz in (z, z + 6.95): tr.seg((x0 - 0.2, 0, zz), (x0 + 0.2, 0, zz), 0.04, (1, 1, 1, a))
            post.append(lambda ov, vp, a=a, z=z: (lambda p: p and ov.pill(p[0] + 30, p[1] - 33, [("70 m", True)], a))(proj(vp, (1.0, 0, z + 3.5))))
        post.append(lambda ov, vp: ov.title(None, ["Comment une fusée", "revient se poser ?"], a=clamp01(t / 0.4) * clamp01((P[0] - t) / 0.3)))
        flames_on = 9 if t > 0.6 else 0
        return ob, sky, hz, eye, tgt, tr, post, flames_on

    if t < P[1]:  # ---------------------------------------------------------------- P1 : mauvais sens, retournement
        sky = sky_space(1.0); hz = 0.30
        th0 = 0.85
        th = th0 + (-1.95 - th0) * ease((t - K["retourne"]) / 1.7)
        Ms = RY(th) @ T(0, 0, -2.1)  # pivot au milieu de l'étage
        sep = t >= K["sep"]
        if not sep:
            ob += full_rocket(Ms, t, flame=True)
        else:
            ds = (t - K["sep"])
            M2 = RY(th0) @ T(0, 0, -2.1 + 4.25 + 0.25 * ds + 0.9 * ds ** 2)
            ob += [("s2", M2, WHITE, (0, 0, 0), 0.35, 0, 30), ("fairing", M2 @ T(0, 0, 1.5), WHITE, (0, 0, 0), .4, 0, 40)]
            if ds > 0.5:
                ob.append(("flame", M2 @ T(0, 0, -0.02) @ Sx(1.3, 1.3, 1.5 * (1 + 0.06 * math.sin(t * 50))), (1, .6, .2), ORANGE_E, 0, 0, 1))
            f3 = 3 if t > K["rallume1"] else 0
            ob += stage_objects(Ms, flames=f3, flame_len=1.4 * clamp01((t - K["rallume1"]) / 0.3), t=t)
            flames_on = f3
        ob.append(("ball", T(0, 60, -186) @ Sx(160, 160, 160), (0.025, 0.08, 0.20), (0.0, 0.006, 0.02), 0.15, 0, 8))
        eye = (2.0, -21.0, 2.2); tgt = (0.6, 0, 0.4)
        tr = Tris(eye, tgt)
        for k in range(len(STARS)):
            p = np.array(eye) + STARS[k] * 120
            if p[2] > -10: tr.quad(p, STAR_S[k], STAR_S[k], (1, 1, 1, 0.85))
        earth_glow(tr)
        if K["sep"] - 0.05 < t < K["sep"] + 0.9:  # flash de séparation + débris
            age = t - K["sep"]
            c = (Ms @ np.array([0, 0, 4.2, 1.0], "f4"))[:3]
            tr.blob(c, 0.6 + age * 4.0, (1, 0.95, 0.85, max(0.0, 0.9 - age * 1.4)))
            for j in range(18):
                d = np.array([math.cos(j * 2.4), math.sin(j * 1.3) * 0.4, math.sin(j * 2.4)])
                tr.quad(c + d * age * 3.5, 0.05, 0.05, (1, 0.9, 0.7, max(0.0, 1 - age * 1.2)))
            FX["flash"] = max(0.0, 0.5 - age * 2.5)
            FX["shake"] = 0.08 * max(0.0, 1 - age * 2)
        if sep and t > K["rallume1"]:
            plume(tr, Ms, t, length=0.5, col=(0.9, 0.85, 0.8), alpha=0.25)
            FX["shake"] = 0.04
        # gaz froids
        if K["retourne"] - 0.1 < t < K["retourne"] + 1.9:
            for j in range(10):
                age = (t - K["retourne"] - j * 0.17)
                if 0 < age < 0.7:
                    s = 1 if j % 2 else -1
                    top = Ms @ np.array([0, 0, 4.1, 1.0], "f4"); side = Ms @ np.array([s, 0, 0, 0], "f4")
                    c = top[:3] + side[:3] * (0.25 + age * 1.4)
                    tr.blob(c, 0.12 + age * 0.5, (0.9, 0.95, 1.0, 0.7 * (1 - age / 0.7)))
        # flèche de vitesse
        if K["sep"] + 0.3 < t:
            v = 1.0 - 2.0 * ease((t - K["rallume1"] - 0.3) / (K["demi"] - K["rallume1"] + 0.3))
            if abs(v) > 0.08:
                L = 2.6 * v
                a = clamp01((t - K["sep"] - 0.3) / 0.4)
                col = (1, 1, 1, a) if v > 0 else (0.35, 0.65, 1.0, a)
                tr.arrow((0.0, -0.5, -2.6), (L, -0.5, -2.6 + 0.6 * abs(v)), 0.09, col)
        if K["sep"] + 0.4 < t < K["retourne"] - 0.2:
            a = clamp01((t - K["sep"] - 0.4) / 0.3) * clamp01((K["retourne"] - 0.2 - t) / 0.3)
            post.append(lambda ov, vp, a=a: ov.pill(W / 2, 1420, [("plusieurs fois la", False), ("vitesse du son", True)], a, "c"))
        if t > K["demi"]:
            a = clamp01((t - K["demi"]) / 0.3)
            post.append(lambda ov, vp, a=a: ov.pill(W / 2, 1420, [("Boostback :", False), ("demi-tour", True)], a, "c"))
        post.append(lambda ov, vp: ov.title(*TITLES[0], a=clamp01((t - P[0]) / 0.3)))
        return ob, sky, hz, eye, tgt, tr, post, flames_on

    if t < P[2]:  # ---------------------------------------------------------------- P2 : rentrée
        u = clamp01((t - P[1]) / (P[2] - P[1]))
        sky = sky_space(1.0 - 0.45 * u); hz = 0.30
        burn = t > K["rallume2"]
        heat = clamp01((t - K["en"]) / 2.0) * (1 - 0.7 * clamp01((t - K["rallume2"]) / 1.5))
        M = T(0, 0, -2.0) @ RY(0.05 * math.sin(t * 1.3))
        ob += stage_objects(M, flames=3 if burn else 0, flame_len=1.2 * clamp01((t - K["rallume2"]) / 0.3), t=t,
                            soot=0.55 * clamp01((t - K["en"]) / 6))
        ob.append(("ball", T(0, 60, -186 + 40 * u) @ Sx(160, 160, 160), (0.025, 0.08, 0.20), (0.0, 0.006, 0.02), 0.15, 0, 8))
        eye = (3.0, -17.0, -0.8); tgt = (0, 0, 0.0)
        tr = Tris(eye, tgt)
        for k in range(len(STARS)):
            p = np.array(eye) + STARS[k] * 120
            if p[2] > -10: tr.quad(p, STAR_S[k], STAR_S[k], (1, 1, 1, 0.85 * (1 - u)))
        for k in range(36):  # traînées (l'étage tombe : l'air remonte)
            ph = (SMOKE[k % 70, 0] + t * (0.9 + SMOKE[k % 70, 1])) % 1.0
            x = (SMOKE[k % 70, 2] - 0.5) * 7; y = (SMOKE[k % 70, 3] - 0.5) * 3
            z = -6 + ph * 14
            tr.seg((x, y, z), (x, y, z + 0.5), 0.015, (0.8, 0.85, 1.0, 0.10 * u + 0.03))
        earth_glow(tr, 1 - u)
        if heat > 0.02:
            sparks(tr, M, t, heat)
            ob.append(("ball", M @ T(0, 0, 1.2) @ Sx(0.36, 0.36, 2.0), (1, .4, .1), (0.9 * heat, 0.25 * heat, 0.05 * heat), 0, 0, 1))
            FX["tint"] = 0.22 * heat; FX["shake"] = 0.05 * heat
            ob.append(("ball", M @ T(0, 0, -0.35) @ Sx(0.32, 0.32, 0.42), (1, .5, .2), (2.6 * heat, 0.9 * heat, 0.25 * heat), 0, 0, 1))
            for j in range(12):  # plasma sous l'étage
                ph = (j / 26 + t * 1.7) % 1.0
                ang = j * 2.4
                c = (math.cos(ang) * (0.15 + ph * 0.5), math.sin(ang) * 0.3, -2.3 + ph * 2.2)
                tr.blob(c, 0.45 + 0.4 * (1 - ph), (1.0, 0.5 + 0.3 * ph, 0.2, heat * 0.45 * (1 - ph)))
        if burn:
            plume(tr, M, t, length=0.6, col=(1.0, 0.75, 0.5), alpha=0.3)
        if t > K["s70"] - 0.2:
            alt = int(round(70 - 30 * ease((t - K["s70"]) / max(0.5, K["rallume2"] - K["s70"] + 0.6))))
            a = clamp01((t - K["s70"] + 0.2) / 0.3)
            post.append(lambda ov, vp, alt=alt, a=a: ov.pill(W / 2, 1420, [("Altitude", False), (f"{alt} km", True)], a, "c"))
        post.append(lambda ov, vp: ov.title(*TITLES[1], a=clamp01((t - P[1]) / 0.3)))
        return ob, sky, hz, eye, tgt, tr, post, 3 if burn else 0

    if t < P[3]:  # ---------------------------------------------------------------- P3 : ailerons
        sky = sky_space(0.45 - 0.35 * clamp01((t - P[2]) / 6)); hz = 0.35
        fins = ease((t - K["ailerons"] - 0.1) / 0.7)
        wob = (1 - 0.9 * fins)
        M = T(0, 0, -2.4) @ RY(0.32 * wob * math.sin(t * 2.3)) @ RX(0.18 * wob * math.sin(t * 1.7 + 1))
        ob += stage_objects(M, fins=fins, t=t, soot=0.55)
        zoom = ease((t - K["ailerons"] + 0.2) / 0.8) * (1 - ease((t - K["ailerons"] - 2.6) / 0.8))
        top = (M @ np.array([0, 0, 4.0, 1.0], "f4"))[:3]
        eye = lerp((3.4, -13.0, 2.6), tuple(top + np.array([2.2, -4.2, 1.6])), zoom)
        tgt = lerp((0, 0, 0.8), tuple(top), zoom)
        tr = Tris(eye, tgt)
        clouds(tr, 0.5, t, 16.0, alpha=0.6)
        for k in range(40):
            ph = (SMOKE[k % 70, 0] + t * (1.4 + SMOKE[k % 70, 1])) % 1.0
            x = (SMOKE[k % 70, 2] - 0.5) * 6 + (k // 70) * 0.7; y = (SMOKE[k % 70, 3] - 0.5) * 4
            z = -5 + ph * 12
            tr.seg((x, y, z), (x, y, z + 0.6), 0.015, (1, 1, 1, 0.12))
        if t > K["ailerons"] + 0.6:
            a = clamp01((t - K["ailerons"] - 0.6) / 0.3)
            def lab(ov, vp, a=a, M=M):
                p = proj(vp, tuple((M @ np.array([0.45, 0, 4.0, 1.0], "f4"))[:3]))
                if p: ov.pill(p[0] + 40, p[1] - 120, [("4", True), ("ailerons en grille", False)], a)
            post.append(lab)
        post.append(lambda ov, vp: ov.title(*TITLES[2], a=clamp01((t - P[2]) / 0.3)))
        return ob, sky, hz, eye, tgt, tr, post, 0

    if t < P[4]:  # ---------------------------------------------------------------- P4 : atterrissage au sol
        sky = sky_space(0.0); hz = 0.40
        z, v = kin(t, K["dernier"], K["zero"], 8.0, 0.87)
        legs = ease((t - (K["zero"] - 0.9)) / 0.7)
        burn = K["dernier"] <= t < K["zero"] + 0.05
        M = T(0, 0, z)
        ob += stage_objects(M, fins=1.0, legs=legs, flames=1 if burn else 0, flame_len=1.5, t=t, soot=0.55)
        ob += ground() + pad()
        cz = z + 2.0
        wide = ease((t - (K["zero"] - 2.5)) / 2.5)
        eye = (3.5 + 2 * wide, -16.0 - 4 * wide, cz - 0.5 + (2.5 - cz + 0.5) * wide * 0.0 + 1.0 * wide)
        tgt = (0, 0, cz * (1 - wide) + 2.2 * wide)
        eye = (eye[0], eye[1], max(1.2, eye[2]))
        tr = Tris(eye, tgt)
        if z > 14: clouds(tr, tgt[2], t, 14.0, alpha=0.55 * clamp01((z - 14) / 10))
        if burn:
            plume(tr, M, t, length=0.35 * min(1.0, max(0.25, z / 6)), alpha=0.35)
            if z < 6: tr.blob((0, 0, 0.2), 3.0, (1.0, 0.6, 0.25, 0.45 * (1 - z / 6)))
            FX["shake"] = 0.05
        if z > 3:
            for k in range(30):
                ph = (SMOKE[k % 70, 0] + t * (0.7 + SMOKE[k % 70, 1] * 0.6) * max(0.2, v / 11)) % 1.0
                x = (SMOKE[k % 70, 2] - 0.5) * 6; y = (SMOKE[k % 70, 3] - 0.5) * 4
                zz = tgt[2] - 6 + ph * 12
                tr.seg((x, y, zz), (x, y, zz + 0.6), 0.015, (1, 1, 1, 0.12))
        if K["meme"] - 0.1 < t < K["dernier"] - 0.3:
            a = clamp01((t - K["meme"] + 0.1) / 0.3) * clamp01((K["dernier"] - 0.3 - t) / 0.3)
            c = np.array([1.3, 0, z + 3.2])
            tr.arrow(c, c + (0, 0, 2.4), 0.14, (1.0, 0.55, 0.15, a))
            tr.arrow(c + (0.7, 0, 0), c + (0.7, 0, -1.5), 0.14, (1, 1, 1, a))
            def lab(ov, vp, a=a, c=c):
                p1 = proj(vp, tuple(c + (0.0, 0, 2.6))); p2 = proj(vp, tuple(c + (0.7, 0, -1.7)))
                if p1: ov.text(p1[0], p1[1] - 60, "poussée", 44, (255, 160, 70), a, "c")
                if p2: ov.text(p2[0], p2[1] + 10, "poids", 44, (255, 255, 255), a, "c")
            post.append(lab)
        if t > K["dernier"] - 0.3:
            a = clamp01((t - K["dernier"] + 0.3) / 0.3)
            frac = v / (8.0 * (K["zero"] - K["dernier"]))
            def spd(ov, vp, a=a, frac=frac):
                ov.pill(W / 2, 1420, [("Vitesse", False), ("0 km/h" if frac <= 0.001 else "▮" * max(1, int(round(frac * 8))), True)], a, "c")
            post.append(spd)
        post.append(lambda ov, vp: ov.title(*TITLES[3], a=clamp01((t - P[3]) / 0.3)))
        if t > K["zero"] - 0.4:
            age = t - K["zero"] + 0.4
            for k in range(36):
                ang = k * 0.1745 + 0.3 * math.sin(k)
                rr_ = 0.5 + age * (2.6 + 0.8 * math.sin(k * 3))
                c = (math.cos(ang) * rr_, math.sin(ang) * rr_, 0.35 + 0.25 * (k % 4) + age * 0.3)
                tr.blob(c, 0.6 + age * 0.9, (0.82, 0.82, 0.84, max(0.0, 0.6 - age * 0.22)))
        if K["zero"] < t < K["zero"] + 0.6:
            FX["shake"] = 0.12 * (1 - (t - K["zero"]) / 0.6); FX["flash"] = 0.25 * (1 - (t - K["zero"]) / 0.3)
        return ob, sky, hz, eye, tgt, tr, post, 1 if burn else 0

    if t < K["outro"]:  # ------------------------------------------------------------ P5 : barge en mer
        sky = sky_space(0.0); hz = 0.40
        tb, tz = K["jambes"] - 1.1, K["touche"]
        z, v = kin(t, tb, tz, 3.0, 1.18)
        legs = ease((t - K["jambes"]) / 0.7)
        burn = tb <= t < tz + 0.05
        M = T(0, 0, z)
        ob += stage_objects(M, fins=1.0, legs=legs, flames=1 if burn else 0, flame_len=1.4, t=t, soot=0.55)
        ob += ocean() + barge()
        reveal = ease((t - K["pleine"] + 0.4) / 1.6)
        cz = z + 2.0
        eye = (3.0 + 4 * reveal, -15.0 - 8 * reveal, cz - 1.0 * (1 - reveal) + (4.5 - cz) * reveal * 0.0 + 3.0 * reveal)
        tgt = (0, 0, cz * (1 - reveal) + max(2.5, cz * 0.45) * reveal)
        tr = Tris(eye, tgt)
        if z > 14: clouds(tr, tgt[2], t, 10.0, alpha=0.5 * clamp01((z - 14) / 10))
        if burn:
            plume(tr, M, t, length=0.35 * min(1.0, max(0.25, z / 6)), alpha=0.35)
            if z < 7: tr.blob((0, 0, 0.5), 3.4, (1.0, 0.6, 0.25, 0.5 * (1 - z / 7)))
            FX["shake"] = 0.05
        for k in range(60):  # vagues : petites lignes claires sur l'eau
            x = (SMOKE[k % 70, 0] - 0.5) * 40; y = (SMOKE[k % 70, 1] - 0.5) * 30 + 5
            ph = math.sin(t * 1.5 + k)
            tr.seg((x - 0.4, y, 0.02), (x + 0.4, y, 0.02), 0.05, (0.7, 0.85, 1.0, 0.18 + 0.1 * ph))
        if t < K["pleine"] - 0.2:
            a = clamp01((t - P[4] - 1.0) / 0.3) * clamp01((K["pleine"] - 0.2 - t) / 0.3)
            fuel = 1 - ease((t - P[4] - 1.0) / 2.5) * 0.9
            post.append(lambda ov, vp, a=a, fuel=fuel: ov.pill(W / 2, 1420, [("Carburant", False), ("▮" * max(1, int(round(fuel * 8))), True)], a, "c"))
        if t > K["barge"] - 0.2:
            a = clamp01((t - K["barge"] + 0.2) / 0.3) * clamp01((K["jambes"] - 0.1 - t) / 0.3)
            def lab(ov, vp, a=a):
                p = proj(vp, (0, -1.6, 0.6))
                if p and a > 0: ov.pill(p[0], p[1] + 40, [("barge", False), ("autonome", True)], a, "c")
            post.append(lab)
        if t > tz - 0.4:
            age = t - tz + 0.4
            for k in range(40):
                ang = k * 0.157 + 0.3 * math.sin(k)
                rr_ = 0.5 + age * (2.4 + 0.8 * math.sin(k * 3))
                c = (math.cos(ang) * rr_, math.sin(ang) * rr_, 0.7 + 0.25 * (k % 4) + age * 0.4)
                tr.blob(c, 0.6 + age * 0.9, (0.86, 0.87, 0.9, max(0.0, 0.6 - age * 0.25)))
            if age > 0.4:
                for j in range(30):  # gerbes d'eau sur les bords de la barge
                    a_ = age - 0.4; sx = 2.6 * (1 if j % 2 else -1)
                    c = (sx + (j % 5 - 2) * 0.3 * a_, (j % 7 - 3) * 0.45, 0.3 + 3.0 * a_ - 4.0 * a_ * a_)
                    if c[2] > 0: tr.quad(c, 0.06, 0.06, (0.85, 0.93, 1.0, max(0.0, 0.8 - a_ * 0.8)))
        if tz < t < tz + 0.6:
            FX["shake"] = 0.12 * (1 - (t - tz) / 0.6); FX["flash"] = 0.25 * (1 - (t - tz) / 0.3)
        post.append(lambda ov, vp: ov.title(*TITLES[4], a=clamp01((t - P[4]) / 0.3)))
        return ob, sky, hz, eye, tgt, tr, post, 1 if burn else 0

    # -------------------------------------------------------------------------------- outro
    sky = sky_space(0.0); hz = 0.40
    u = t - K["outro"]
    ob += stage_objects(T(0, 0, 1.18), fins=1.0, legs=1.0, t=t, soot=0.55) + ocean() + barge()
    ang = -0.5 + 0.10 * u
    eye = (17.0 * math.sin(ang), -17.0 * math.cos(ang), 5.0); tgt = (0, 0, 3.6)
    tr = Tris(eye, tgt)
    for k in range(60):
        x = (SMOKE[k % 70, 0] - 0.5) * 40; y = (SMOKE[k % 70, 1] - 0.5) * 30 + 5
        tr.seg((x - 0.4, y, 0.02), (x + 0.4, y, 0.02), 0.05, (0.7, 0.85, 1.0, 0.18 + 0.1 * math.sin(t * 1.5 + k)))
    for k in range(8):
        tr.blob(((CL[k, 0] - 0.5) * 80, 70 + CL[k, 1] * 30, 14 + CL[k, 2] * 10), 6 + 3 * CL[k, 3], (1, 1, 1, 0.35))
    post.append(lambda ov, vp: ov.center_box("Tu viens de faire", "atterrir une fusée", y=250, a=clamp01(u / 0.3)))
    if t > K["le"] - 0.1:
        post.append(lambda ov, vp: ov.pill(W / 2, 520, [("Le même étage :", False), ("+ de 35 vols", True)], clamp01((t - K["le"] + 0.1) / 0.3), "c"))
    if t > K["abo"] - 0.1:
        post.append(lambda ov, vp: ov.pill(W / 2, 1500, [("Abonne-toi pour la suite", True)], clamp01((t - K["abo"] + 0.1) / 0.3), "c"))
    return ob, sky, hz, eye, tgt, tr, post, 0


def captions(t, words, chunks):
    idx = -1
    for i, w in enumerate(words):
        if w["t"] <= t: idx = i
    if idx < 0: return None
    for ci, ch in enumerate(chunks):
        if idx in ch:
            nxt = chunks[ci + 1][0] if ci + 1 < len(chunks) else None
            last = words[ch[-1]]
            if nxt is None and t > last["t"] + last["d"] + 0.8: return None
            txt = []
            for j in ch:
                w_ = words[j]["w"]
                if j > 0 and words[j - 1]["w"] == "Problème" and w_ in NUM: w_ = NUM[w_]
                txt.append(w_)
            cur = ch.index(idx) if t < words[idx]["t"] + words[idx]["d"] + 0.15 else -1
            return txt, cur
    return None


def render(voice, words_path, out, t0=0.0, t1=None, step=1):
    words = json.load(open(words_path)); K = build(words); chunks = make_chunks(words)
    dur = K["end"] if t1 is None else t1
    rr = EduRenderer()
    tmp = tempfile.mkdtemp(); vid = os.path.join(tmp, "v.mp4")
    p = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                          "-r", str(FPS // step), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "19",
                          "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    flame_track = []
    n0, n1 = int(t0 * FPS), int(dur * FPS)
    for n in range(n0, n1, step):
        t = n / FPS
        FX.clear()
        ob, sky, hz, eye, tgt, tr, post, fl = frame(t, K, rr)
        flame_track.append((t, fl))
        sh = shake(t, FX.get("shake", 0.0)); eye = tuple(np.array(eye) + sh); tgt = tuple(np.array(tgt) + sh * 0.6)
        fov = 34.0
        for x in K["P"] + [K["outro"]]:
            if x <= t < x + 0.6: fov = 34.0 - 6.0 * (1 - ease((t - x) / 0.6)); FX["flash"] = max(FX.get("flash", 0), 0.55 * (1 - (t - x) / 0.18))
        fr, vp = rr.render({"objects": ob, "sky": sky, "hz": hz, "tris": tr.arr()}, eye, tgt, fov=fov)
        if FX.get("tint", 0) > 0:
            yy, xx = np.mgrid[0:H:8, 0:W:8]
            vig = ((xx / W - 0.5) ** 2 + (yy / H - 0.5) ** 2) * 2.2
            m = np.clip(vig * FX["tint"] * 2, 0, 0.5).repeat(8, 0).repeat(8, 1)[:H, :W, None]
            fr = (fr * (1 - m) + np.array([255, 90, 20]) * m).astype(np.uint8)
        if FX.get("flash", 0) > 0:
            fr = (fr + (255 - fr.astype("f4")) * min(0.9, FX["flash"])).astype(np.uint8)
        ov = Overlay()
        for f_ in post: f_(ov, vp)
        cap = captions(t, words, chunks)
        if cap: ov.caption(*cap)
        p.stdin.write(ov.apply(fr).tobytes())
    p.stdin.close(); p.wait()
    # ---- audio : voix + ambiance + moteurs + transitions
    au = Audio(dur)
    au.tone(0.0, 55.0, dur, 0.05, 0.0, 0.3); au.tone(0.0, 82.4, dur, 0.03, 0.0, 0.2)
    prev = 0
    for (tt, fl) in flame_track:
        if fl: au.noise(tt, 1.0 / (FPS / step) + 0.02, 0.05 * (1 + fl / 3), 0.0, lp=60, seed=int(tt * 100))
    for x in K["P"] + [K["outro"]]:
        if t0 <= x < dur:
            au.noise(x - 0.25, 0.7, 0.10, 4.0, lp=25, seed=int(x)); au.tone(x, 880, 0.25, 0.04, 14)
    for x in (K["zero"], K["touche"]):
        au.noise(x, 1.2, 0.12, 3.0, lp=40, seed=7)
    sfx = os.path.join(tmp, "sfx.wav")
    buf = au.buf[int(t0 * SR):int(dur * SR)]
    pk = np.max(np.abs(buf)) or 1
    with wave.open(sfx, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.tanh(buf / pk) * 0.30 * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-ss", str(t0), "-i", voice, "-i", sfx,
                    "-filter_complex", "[1:a]volume=1.0,apad[v];[2:a]volume=1.0[s];[v][s]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", out], check=True)
    return dict(duration=round(dur - t0, 2))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True); ap.add_argument("--words", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--t0", type=float, default=0.0); ap.add_argument("--t1", type=float); ap.add_argument("--step", type=int, default=1)
    a = ap.parse_args()
    print(render(a.voice, a.words, a.out, a.t0, a.t1, a.step))
