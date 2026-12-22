# The real free model answers the Agent's prompt: does the answer parse, and does the program run?
import os, sys, time, threading, tempfile
g = {"__name__": "lc"}; exec(compile(open("tests/legend_code_main.py", encoding="utf-8").read(), "lc", "exec"), g)
ai = g["AIClient"]({"ai_provider": "free"})
for i, want in enumerate(("A command line quiz about Saudi cities with 5 questions and a score", "برنامج يحسب معدل الدرجات من ملف grades.txt ويسوي الملف لو ما كان موجود")):
    t = time.time()
    try: out = "".join(ai._free(g["AGENT_SYSTEM"] % "Arabic", [{"role": "user", "content": "Request: " + want}], threading.Event(), 8000))
    except Exception as e: print("== ask", i, "ERR", ai.friendly(e)[:200], flush=True); time.sleep(62); continue
    r = g["agent_parse"](out); d = tempfile.mkdtemp()
    for f, c in r["files"].items():
        p = os.path.join(d, *f.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, "w", encoding="utf-8").write(c)
    print("== ask", i, "%.0fs" % (time.time() - t), "plan:", r["plan"][:120], "| files:", {k: v.count("\n") for k, v in r["files"].items()}, "| run:", r["run"], "|", g["agent_try"](sys.executable, d, r["run"]) if r["run"] else out[:400], flush=True)
    time.sleep(62)
