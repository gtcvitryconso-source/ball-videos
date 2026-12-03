"""Montage vertical à partir d'images NASA : plans recadrés 9:16 + zoom lent + voix + sous-titres + étiquettes."""
import json, math, os, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image
sys.path.insert(0, "/home/claude/v")
from edu3d import Overlay, make_chunks, NUM, clamp01, ease, W, H, FPS, SR, F, FONT_BOLD
from studio3d import Audio

HERE = os.path.dirname(os.path.abspath(__file__))
M = 1.12  # marge pour le zoom

# (début, fin, fichier, t source, vitesse, x centre du recadrage [0..1], zoom début, zoom fin)
SEGS = [
    (0.00, 4.60, "reentry_cam.mp4", 440.0, 2.0, 0.62, 1.00, 1.10),
    (4.60, 8.60, "reentry_cam.mp4", 638.0, 2.0, 0.50, 1.10, 1.00),
    (8.60, 12.30, "reentry_cam.mp4", 676.0, 3.0, 0.42, 1.00, 1.08),
    (12.30, 15.00, "chutes_cam.mp4", 482.0, 1.6, 0.42, 1.08, 1.00),
    (15.00, 16.90, "chutes_cam.mp4", 572.0, 4.0, 0.40, 1.00, 1.06),
    (16.90, 18.60, "chutes_ext_hd.mp4", 7.45, 1.0, 0.45, 1.06, 1.00),
    (18.60, 22.20, "splash_track.mp4", 131.6, 1.0, 0.50, 1.00, 1.10),
]


def seg_frames(seg):
    t0, t1, f, ss, sp, cx, z0, z1 = seg[:8]
    cy = seg[8] if len(seg) > 8 else 0.5
    n = int(round((t1 - t0) * FPS))
    hh = int(H * M); ww = int(W * M)
    vf = (f"setpts=PTS/{sp},fps={FPS},eq=contrast=1.07:saturation=1.18,"
          f"scale=-2:{hh}:flags=lanczos,crop={ww}:{hh}:'max(0,min(iw-{ww},iw*{cx}-{ww}/2))':0")
    p = subprocess.Popen(["ffmpeg", "-loglevel", "error", "-ss", str(ss), "-i", os.path.join(HERE, f), "-vf", vf,
                          "-frames:v", str(n), "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    last = None
    for i in range(n):
        buf = p.stdout.read(ww * hh * 3)
        if len(buf) == ww * hh * 3: last = np.frombuffer(buf, np.uint8).reshape(hh, ww, 3)
        z = z0 + (z1 - z0) * ease(i / max(1, n - 1))
        cw = min(ww, int(round(W * M / z))); ch = min(hh, int(round(H * M / z)))
        x0 = (ww - cw) // 2; y0 = int(round((hh - ch) * cy))
        im = Image.fromarray(last[y0:y0 + ch, x0:x0 + cw]).resize((W, H), Image.BILINEAR)
        yield np.array(im)
    p.stdout.close(); p.wait()


def captions(t, words, chunks):
    idx = -1
    for i, w in enumerate(words):
        if w["t"] <= t: idx = i
    if idx < 0: return None
    for ci, ch in enumerate(chunks):
        if idx in ch:
            last = words[ch[-1]]
            if ci + 1 == len(chunks) and t > last["t"] + last["d"] + 0.8: return None
            txt = [(NUM.get(words[j]["w"], words[j]["w"]) if j > 0 and words[j - 1]["w"] == "Problème" else words[j]["w"]) for j in ch]
            cur = ch.index(idx) if t < words[idx]["t"] + words[idx]["d"] + 0.15 else -1
            return txt, cur
    return None


def main(voice, words_path, out, cfg_path=None):
    global SEGS
    cfg = {}
    if cfg_path:
        exec(open(cfg_path).read(), cfg); SEGS = cfg["SEGS"]
    words = json.load(open(words_path)); chunks = make_chunks(words, 20)
    find = lambda s, after=0.0: next(w["t"] for w in words if w["w"] == s and w["t"] >= after)
    P = [w["t"] for w in words if w["w"] == "Problème"]
    end = SEGS[-1][1]
    if cfg:
        Pe = P + [cfg["END_P"](words, find)]
        TITLES = [(Pe[i], Pe[i + 1], f"Problème {i + 1}", big) for i, big in enumerate(cfg["TITLES"])]
        PILLS = cfg["PILLS"](find, P)
        HOOK = cfg["HOOK"]; CTA = cfg["CTA"](find)
    else:
        k_q = find("quarante"); k_d = find("deux", P[0] + 1); k_p = find("parachutes"); k_tr = find("trentaine"); k_to = find("touche")
        TITLES = [(P[0], P[1], "Problème 1", ["L'air devient", "du feu"]), (P[1], end, "Problème 2", ["Il faut", "freiner"])]
        PILLS = [(k_q, P[0], [("Vitesse", False), ("≈ 40 000 km/h", True)]),
                 (k_d, P[1], [("Bouclier thermique", False), ("≈ 2 800 °C", True)]),
                 (k_p, k_to - 0.2, [("11", True), ("parachutes au total", False)]),
                 (k_tr, end, [("Impact", False), ("≈ 30 km/h", True)])]
        HOOK = ["Comment on revient", "de la Lune ?"]; CTA = None
    tmp = tempfile.mkdtemp(); vid = os.path.join(tmp, "v.mp4")
    enc = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                            "-r", str(FPS), "-i", "-", "-c:v", "libx264", "-preset", "veryfast", "-crf", "18",
                            "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    n = 0
    for seg in SEGS:
        for fr in seg_frames(seg):
            t = n / FPS; n += 1
            ov = Overlay()
            if t < P[0]:
                ov.title(None, HOOK, a=clamp01(t / 0.3) * clamp01((P[0] - t) / 0.25))
            for (a, b, sm, big) in TITLES:
                if a <= t < b: ov.title(sm, big, a=clamp01((t - a) / 0.25))
            for (a, b, parts) in PILLS:
                if a - 0.1 < t < b:
                    ov.pill(W / 2, 1420, parts, clamp01((t - a + 0.1) / 0.25) * clamp01((b - t) / 0.2), "c")
            if CTA:
                a0, big = CTA
                if t > a0 - 0.1:
                    ov.center_box("", big, y=250, a=clamp01((t - a0 + 0.1) / 0.3))
            ov.text(W / 2, H - 150, "Images : NASA", 30, (255, 255, 255), 0.75, "c")
            cap = captions(t, words, chunks)
            if cap: ov.caption(*cap, y=1250)
            img = ov.apply(fr)
            for x in P:  # flash blanc à chaque « Problème »
                if x <= t < x + 0.15: img = (img + (255 - img.astype("f4")) * 0.6 * (1 - (t - x) / 0.15)).astype(np.uint8)
            enc.stdin.write(img.tobytes())
    enc.stdin.close(); enc.wait()
    # ---- sons : nappe grave + souffle de rentrée + whoosh aux coupes + impact
    au = Audio(end)
    au.tone(0.0, 55.0, end, 0.05, 0.0, 0.3); au.tone(0.0, 82.4, end, 0.03, 0.0, 0.2)
    fire = cfg.get("FIRE", (4.6, 12.3))
    if fire[1] > fire[0]:  # grondement continu (pas de pulsation régulière)
        au.noise(fire[0], fire[1] - fire[0], 0.05, 0.0, lp=50, seed=1)
    for seg in SEGS[1:]:
        au.noise(seg[0] - 0.2, 0.5, 0.08, 5.0, lp=25, seed=int(seg[0] * 10))
    for x in (cfg.get("IMPACTS", []) if cfg else [k_to - 0.05]):
        au.noise(x, 1.4, 0.22, 2.5, lp=35, seed=11)
    sfx = os.path.join(tmp, "sfx.wav"); buf = au.buf; pk = np.max(np.abs(buf)) or 1
    with wave.open(sfx, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.tanh(buf / pk) * 0.28 * 32767).astype(np.int16).tobytes())
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid, "-i", voice, "-i", sfx, "-filter_complex",
                    "[1:a]apad[v];[v][2:a]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[a]",
                    "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", out], check=True)


if __name__ == "__main__":
    main(*sys.argv[1:5])
