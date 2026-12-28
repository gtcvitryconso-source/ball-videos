import json, sys
cfg = {}; exec(open(sys.argv[1]).read(), cfg)
words = json.load(open(sys.argv[2]))
P = [w["t"] for w in words if w["w"] == "Problème"]
def find(s, after=0.0):
    r = next((w["t"] for w in words if w["w"] == s and w["t"] >= after), None)
    if r is None: print("MISSING", s, after); return 0
    return r
for a, b, parts in cfg["PILLS"](find, P):
    print(f"{a:6.1f} {b:6.1f} {' '.join(p for p,_ in parts)}" + ("  <-- BAD" if b <= a else ""))
print("END_P", cfg["END_P"](words, find), "last seg", cfg["SEGS"][-1][1])
