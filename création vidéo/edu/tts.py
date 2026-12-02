import asyncio, json, os, sys, edge_tts
async def run(voice, text, out, rate="+8%"):
    c = edge_tts.Communicate(text, voice, rate=rate, proxy=os.environ.get("HTTPS_PROXY"), boundary="WordBoundary")
    words = []
    with open(out, "wb") as f:
        async for ch in c.stream():
            if ch["type"] == "audio": f.write(ch["data"])
            elif ch["type"] == "WordBoundary":
                words.append(dict(t=ch["offset"]/1e7, d=ch["duration"]/1e7, w=ch["text"]))
    json.dump(words, open(out.rsplit(".",1)[0]+".words.json","w"), ensure_ascii=False, indent=0)
    return len(words)
voice, src, out = sys.argv[1:4]
print(asyncio.run(run(voice, open(src).read(), out)))
