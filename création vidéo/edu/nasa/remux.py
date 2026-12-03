"""Refait uniquement la bande-son d'un épisode déjà rendu (vidéo copiée telle quelle)."""
import json, os, subprocess, sys, tempfile, wave
import numpy as np
sys.path.insert(0, "/home/claude/v")
from studio3d import Audio, SR

voice, words_path, cfg_path, vid_in, out = sys.argv[1:6]
cfg = {}; exec(open(cfg_path).read(), cfg)
end = cfg["SEGS"][-1][1]
au = Audio(end)
au.tone(0.0, 55.0, end, 0.05, 0.0, 0.3); au.tone(0.0, 82.4, end, 0.03, 0.0, 0.2)
fire = cfg.get("FIRE", (0, 0))
if fire[1] > fire[0]:
    au.noise(fire[0], fire[1] - fire[0], 0.05, 0.0, lp=50, seed=1)
for x in cfg.get("IMPACTS", []):
    au.noise(x, 1.4, 0.22, 2.5, lp=35, seed=11)
tmp = tempfile.mkdtemp(); sfx = os.path.join(tmp, "sfx.wav"); buf = au.buf; pk = np.max(np.abs(buf)) or 1
with wave.open(sfx, "wb") as w:
    w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((np.tanh(buf * 1.1) * 32767).astype(np.int16).tobytes())
subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", vid_in, "-i", voice, "-i", sfx, "-filter_complex",
                "[1:a]apad[v];[v][2:a]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.95[a]",
                "-map", "0:v", "-map", "[a]", "-c:v", "copy", "-c:a", "aac", "-b:a", "160k", "-shortest", out], check=True)
print("ok", out)
