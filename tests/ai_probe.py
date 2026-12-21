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
for i in range(3):
    t = time.time()
    try: out = "".join(ai._free(g["AI_SYSTEM"], [{"role": "user", "content": "اشرح: print(sum(range(5)))"}], ev, 300))[:150]
    except Exception as e: out = "ERR " + ai.friendly(e)
    print("== free #%d %.1fs: %s" % (i + 1, time.time() - t, out.replace("\n", " ")), flush=True)
