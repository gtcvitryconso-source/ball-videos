import subprocess, sys, json, io
from PIL import Image, ImageDraw

def dur(f):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))

def grab(f, t, w=240):
    png = subprocess.check_output(["ffmpeg", "-loglevel", "error", "-ss", str(t), "-i", f, "-frames:v", "1",
                                   "-vf", f"scale={w}:-1", "-f", "image2pipe", "-vcodec", "png", "-"])
    return Image.open(io.BytesIO(png)).convert("RGB")

f, n, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
t0 = float(sys.argv[4]) if len(sys.argv) > 4 else 0.0
t1 = float(sys.argv[5]) if len(sys.argv) > 5 else dur(f)
ims = []
for i in range(n):
    t = t0 + (t1 - t0) * (i + 0.5) / n
    im = grab(f, t); ImageDraw.Draw(im).text((5, 5), f"{t:.0f}", fill=(255, 255, 0)); ims.append(im)
c = 6; w, h = ims[0].size
o = Image.new("RGB", (w * c, h * ((n + c - 1) // c)))
for i, im in enumerate(ims): o.paste(im, ((i % c) * w, (i // c) * h))
o.save(out)
