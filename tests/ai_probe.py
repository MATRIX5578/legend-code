import json, time, urllib.request, urllib.parse
UA = "LegendIDE/2.0 (+python-urllib)"
B = {"Authorization": "Bearer unused"}
MSG = [{"role": "system", "content": "You are a coding helper. Reply in Arabic."}, {"role": "user", "content": "اشرح الكود: for i in range(3): print(i)"}]
def req(url, body=None, hdr={}, timeout=40, method=None):
    h = {"User-Agent": UA}; h.update(hdr)
    if body is not None: h["content-type"] = "application/json"
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers=h, method=method), timeout=timeout) as r:
            d = r.read()
            return "OK %.1fs %s" % (time.time() - t, d[:400].decode("utf-8", "replace").replace("\n", " | "))
    except urllib.error.HTTPError as e:
        return "HTTP %s %.1fs %s" % (e.code, time.time() - t, e.read()[:250])
    except Exception as e:
        return "FAIL %.1fs %r" % (time.time() - t, e)
ms = json.loads(urllib.request.urlopen(urllib.request.Request("https://api.llm7.io/v1/models", headers=dict(B, **{"User-Agent": UA}))).read())["data"]
print("llm7 models:", [(m["id"], m.get("tier"), m.get("usage_based_only")) for m in ms])
free = [m["id"] for m in ms if m.get("tier") in ("free", "anonymous", None) or not m.get("usage_based_only")]
for mid in ["default", "fast", "pro"] + free[:8]:
    print("== llm7", mid, "->", req("https://api.llm7.io/v1/chat/completions", {"model": mid, "max_tokens": 80, "messages": MSG}, B), flush=True); time.sleep(1)
for mid in ["openai-fast", "openai", "gpt-oss"]:
    print("== poll POST nostream", mid, "->", req("https://text.pollinations.ai/openai", {"model": mid, "messages": MSG}, timeout=40), flush=True)
print("== poll root POST ->", req("https://text.pollinations.ai/", {"model": "openai", "messages": MSG}), flush=True)
long = "x = 1\n" * 600 + "\nاشرح الكود"
print("== poll GET long ->", req("https://text.pollinations.ai/" + urllib.parse.quote(long) + "?" + urllib.parse.urlencode({"model": "openai", "system": "Reply in Arabic"})), flush=True)
print("== poll GET short ->", req("https://text.pollinations.ai/" + urllib.parse.quote("اشرح for i in range(3)") + "?" + urllib.parse.urlencode({"model": "openai", "system": "Reply in Arabic"})), flush=True)
