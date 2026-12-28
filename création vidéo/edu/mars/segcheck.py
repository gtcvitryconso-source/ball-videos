import sys, subprocess, io, runpy
from PIL import Image, ImageDraw
cfg = runpy.run_path(sys.argv[1]); out = sys.argv[2]
W, H, M = 1080, 1920, 1.12
ims = []
for k, s in enumerate(cfg["SEGS"]):
    t0, t1, f, ss, sp, cx, z0, z1 = s[:8]; cy = s[8] if len(s) > 8 else 0.5
    for frac in (0.1, 0.9):
        st = ss + (t1 - t0) * frac * sp
        hh, ww = int(H * M), int(W * M)
        z = z0 + (z1 - z0) * frac
        cw, ch = int(W * M / z), int(H * M / z)
        vf = (f"scale=-2:{hh},crop={ww}:{hh}:'max(0,min(iw-{ww},iw*{cx}-{ww}/2))':0,"
              f"crop={cw}:{ch}:{(ww-cw)//2}:{int((hh-ch)*cy)},scale=180:320")
        png = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-ss", str(st), "-i", f, "-frames:v", "1", "-vf", vf, "-f", "image2pipe", "-vcodec", "png", "-"])
        im = Image.open(io.BytesIO(png)).convert("RGB")
        ImageDraw.Draw(im).text((4, 4), f"{k}:{t0:.0f}", fill=(255, 255, 0))
        ims.append(im)
c = 12; o = Image.new("RGB", (180 * c, 320 * ((len(ims) + c - 1) // c)))
for i, im in enumerate(ims): o.paste(im, ((i % c) * 180, (i // c) * 320))
o.save(out)
