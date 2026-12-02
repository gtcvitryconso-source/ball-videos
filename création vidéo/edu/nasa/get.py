import json, subprocess, sys, urllib.parse, urllib.request
nid, out = sys.argv[1], sys.argv[2]
d = json.load(urllib.request.urlopen("https://images-api.nasa.gov/asset/" + urllib.parse.quote(nid), timeout=30))
hrefs = [i["href"] for i in d["collection"]["items"] if i["href"].lower().endswith((".mp4", ".mov"))]
pick = next((h for k in ("~large", "~orig", "~medium") for h in hrefs if k in h), hrefs[0])
url = pick.replace("http://", "https://").replace(" ", "%20")
subprocess.run(["curl", "-s", "-m", "280", "-o", out, url], check=True)
print(out, subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height", "-show_entries", "format=duration", "-of", "csv=p=0", out]).decode().split())
