import json, time, threading, urllib.request
g = {"__name__": "lc"}; exec(compile(open("tests/legend_code_main.py", encoding="utf-8").read(), "lc", "exec"), g)
for name, url, page, _ in g["KEY_PRESETS"]:
    base = url.rsplit("/chat/completions", 1)[0]
    try:
        urllib.request.urlopen(urllib.request.Request(base + "/models", headers={"Authorization": "Bearer bad-key", "User-Agent": "x"}), timeout=15)
        print("==", name, "models: 200 (no key needed?)")
    except urllib.error.HTTPError as e:
        print("==", name, "models:", e.code, e.read()[:160])
cfg = {"ai_provider": "free"}; ai = g["AIClient"](cfg); ev = threading.Event()
M = [{"role": "user", "content": "اشرح: print(sum(range(5)))"}]
for url, model, hdr in g["FREE_CANDS"]:
    for sysname, sysp in (("full", g["AI_SYSTEM"]), ("short", "Reply in Arabic.")):
        for mt in (300, 4096):
            t = time.time()
            try: out = "".join(ai._openai_stream(url, model, sysp, M, ev, mt, headers=hdr))[:80]
            except urllib.error.HTTPError as e: out = "HTTP %d %s" % (e.code, e.read()[:200])
            except Exception as e: out = repr(e)
            print("== %s %s sys=%s mt=%d %.1fs: %s" % (url[8:30], model, sysname, mt, time.time() - t, out.replace("\n", " ")), flush=True)
            time.sleep(3)
print("len AI_SYSTEM", len(g["AI_SYSTEM"]))
