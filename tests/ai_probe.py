import json, time, urllib.request, urllib.parse
UA = "LegendIDE/2.0 (+python-urllib)"
def post(url, model, hdr, stream=True):
    body = json.dumps({"model": model, "stream": stream, "max_tokens": 60,
                       "messages": [{"role": "system", "content": "Reply briefly."}, {"role": "user", "content": "Write a python hello world, one line."}]}).encode()
    h = {"content-type": "application/json", "accept": "text/event-stream", "User-Agent": UA}; h.update(hdr)
    t = time.time(); first = None; out = ""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=body, method="POST", headers=h), timeout=40) as r:
            for raw in r:
                if first is None: first = time.time() - t
                out += raw.decode("utf-8", "replace")
                if len(out) > 3000: break
        return "OK first=%.1fs total=%.1fs  %s" % (first or -1, time.time() - t, out[:300].replace("\n", " | "))
    except urllib.error.HTTPError as e:
        return "HTTP %s %.1fs %s" % (e.code, time.time() - t, e.read()[:300])
    except Exception as e:
        return "FAIL %.1fs %r" % (time.time() - t, e)
def get(url, hdr={}):
    t = time.time()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=dict({"User-Agent": UA}, **hdr)), timeout=40) as r:
            return "OK %.1fs %s" % (time.time() - t, r.read()[:1500])
    except urllib.error.HTTPError as e:
        return "HTTP %s %s" % (e.code, e.read()[:300])
    except Exception as e:
        return "FAIL %r" % e
B = {"Authorization": "Bearer unused"}
print("llm7 models:", get("https://api.llm7.io/v1/models", B))
for name, url, model, hdr in [
    ("llm7 default", "https://api.llm7.io/v1/chat/completions", "default", B),
    ("llm7 fast", "https://api.llm7.io/v1/chat/completions", "fast", B),
    ("llm7 codestral", "https://api.llm7.io/v1/chat/completions", "codestral-latest", B),
    ("llm7 gpt-4.1-nano", "https://api.llm7.io/v1/chat/completions", "gpt-4.1-nano-2025-04-14", B),
    ("poll openai", "https://text.pollinations.ai/openai", "openai", {}),
    ("poll openai-fast", "https://text.pollinations.ai/openai", "openai-fast", {}),
    ("gen.poll", "https://gen.pollinations.ai/v1/chat/completions", "openai", {}),
    ("ch.at", "https://ch.at/v1/chat/completions", "gpt-4o", {}),
]:
    print("==", name, "->", post(url, model, hdr), flush=True)
    time.sleep(2)
print("== poll GET ->", get("https://text.pollinations.ai/" + urllib.parse.quote("say hi in one word") + "?model=openai"))
print("== pollinations models ->", get("https://text.pollinations.ai/models")[:800])
