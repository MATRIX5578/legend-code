import os, sys, tempfile, json, time, shutil, tkinter as tk, traceback, subprocess, faulthandler
faulthandler.dump_traceback_later(400, exit=True)
H = os.path.join(tempfile.gettempdir(), "pro_home"); shutil.rmtree(H, ignore_errors=True); os.makedirs(H + "/Documents"); os.environ.update(HOME=H, USERPROFILE=H, LEGEND_NOBOOT="1")
T_ = time.strftime("%Y-%m-%d")
json.dump({"user_name": "Hassan", "name_asked": True, "greeting": False, "account_choice": "guest", "whatsnew_seen": 45, "tour_done": True, "daily_nudged": T_, "recent_files": ["x"], "ai_provider": "free"}, open(H + "/.legend_ide.json", "w"))
sys.argv = ["x"]; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
g = {"__name__": "lc", "__file__": os.path.abspath("tests/legend_code_main.py")}; exec(compile(open("tests/legend_code_main.py", encoding="utf-8").read(), "lc", "exec"), g)
res, errs = [], []; TD = tempfile.gettempdir()
def R(n, ok, info=""): res.append(bool(ok)); print("%s  %s  %s" % ("PASS" if ok else "FAIL", n, str(info)[:170]), flush=True)
tk.Tk.report_callback_exception = lambda s, *a: (errs.append(repr(a[1])), traceback.print_exception(*a))
opened = []; g["webbrowser"].open = lambda u, *a: opened.append(u)
g["messagebox"].askyesno = lambda *a, **k: True
app = g["App"]()
def pump(s, until=None):
    t = time.time()
    while time.time() - t < s:
        app.root.update(); time.sleep(.004)
        if until and until(): return True
def snap(n):
    p = os.path.join("shots", n + ".png")
    try:
        if sys.platform == "darwin": subprocess.run(["screencapture", "-x", p], timeout=20)
        else:
            from PIL import ImageGrab; ImageGrab.grab().save(p)
    except Exception as e: print("no shot", e)
os.makedirs("shots", exist_ok=True)
def shot(n): app.root.update(); snap(n)
pump(5.6); R("news card shows on the first start", getattr(app, "_news_w", None) and app._news_w.winfo_exists()); shot("news")
app._esc(); pump(.3); R("Esc closes it", not app._news_w.winfo_exists()); app._whats_new(); pump(.2); R("news card never comes back", not app._news_w.winfo_exists())
app.cfg["news_seen"] = None; app._whats_new(); R("...even when the settings were reset", not app._news_w.winfo_exists())
app.show_home(); pump(1.6); shot("home")
# languages
for lang, code, want in (("js", "// hi\nconst x = 'a';\nfunction go(n) { return n + 1; }\n", {"cm", "kw", "st", "fn", "nu"}), ("css", ".a { color: #fff; margin: 4px }\n", {"fn", "bi", "nu"}),
        ("html", "<!-- c --><div class=\"a\">let</div><script>let q = 1;</script>", {"cm", "kw", "st", "fn", "nu"}), ("json", '{"a": [1, true, "b"]}', {"fn", "nu", "kw", "st"}), ("md", "# T\n**b** `c`\n", {"kw", "ty", "st"}), ("java", "public class A { int x = 1; }", {"kw", "ty", "nu"})):
    r = g["compute_ranges"](code, lang); R("colours " + lang, want <= {k for k, v in r.items() if v}, {k: [code[a:b] for a, b in v] for k, v in r.items() if v})
ed = app.new_from_template("Web page — HTML, CSS, JavaScript") or app.cur; pump(.4); app.run_current(); pump(.4)
R("Run opens a web page", opened and opened[-1].startswith("http://127"), opened[-1:])
import urllib.request; op = urllib.request.build_opener(urllib.request.ProxyHandler({}))
box = []; import threading; threading.Thread(target=lambda: box.append(op.open(opened[-1]).read()), daemon=True).start(); pump(2, lambda: box); R("preview serves the text", box and b"Clicked" in box[0])
box = []
def bad():
    try: op.open(urllib.request.Request(opened[-1], headers={"Host": "evil.com"})); box.append(200)
    except Exception as e: box.append(getattr(e, "code", e))
threading.Thread(target=bad, daemon=True).start(); pump(2, lambda: box); R("preview refuses other host names", box == [403], box)
ed = app.cur; ed.text.delete("1.0", "end"); ed.text.insert("1.0", "<ul"); e = type("E", (), dict(char=">", keysym="greater", state=0))(); ed._on_keypress(e); R("html tag closes itself", ed.get_text() == "<ul></ul>", ed.get_text())
# lens
ed = app.add_editor(None, "def total(items):\n    result = 0\n    for i in items:\n        result += i.price\n    return reslt\n\n\nprint(total([1, 2])\n", "python"); pump(1.2)
vis = [l.cget("text") for l in ed._lens_pool if l.winfo_ismapped()]; R("error lens: syntax", len(vis) == 1, vis); shot("lens")
ed.text.insert("end-2c", ")"); pump(1.2); vis = [l.cget("text") for l in ed._lens_pool if l.winfo_ismapped()]; R("error lens: unknown name", len(vis) == 1 and "reslt" in vis[0], vis)
app.run_current(); pump(5, lambda: not app.runner.running and app.runner.q.empty()); pump(.5); vis = [l.cget("text") for l in ed._lens_pool if l.winfo_ismapped()]; R("error lens: run error", len(vis) == 2, vis); shot("lens2")
# rename / definition
code = "count = 0  # count here\nfor n in range(3):\n    count += n\nprint('count', count, f\"{count} count\")\n"
ed = app.add_editor(None, code, "python"); ed.text.mark_set("insert", "3.5"); q = g["quick_input"]; g["quick_input"] = lambda *a, **k: "total"; app.rename_symbol(); g["quick_input"] = q
R("rename skips text and comments", ed.get_text() == "total = 0  # count here\nfor n in range(3):\n    total += n\nprint('count', total, f\"{total} count\")\n", ed.get_text())
ed.text.edit_undo(); R("rename is one undo", ed.get_text() == code)
ed = app.add_editor(None, "class A:\n    def go(self):\n        pass\n\n\nx = A()\nx.go()\n", "python"); ed.text.mark_set("insert", "7.3"); app.goto_definition(); R("go to definition", ed.text.index("insert").startswith("2."), ed.text.index("insert"))
# minimap speed
big = "\n".join("def f%d(a, b):\n    return a + b * %d  # note" % (i, i) for i in range(700)); ed = app.add_editor(None, big, "python"); pump(.9); t0 = time.time(); ed._mm_draw(); dt = time.time() - t0
R("minimap drawn", ed._mm_img is not None and dt < .6, "%.0f ms for 1400 lines" % (dt * 1000)); shot("minimap"); ed._mm_jump(type("E", (), dict(y=500))()); R("minimap jumps", ed.text.yview()[0] > .1)
# power
ed.goto(300); pump(.2); app.cfg["power_mode"] = True; t0 = time.time()
for i in range(60): ed.text.insert("insert", "x"); app.power_hit(ed); app.root.update()
R("power mode", ed._pw["combo"] == 60 and app._st()["n"].get("combo") == 50, "%.1f ms per key" % ((time.time() - t0) / 60 * 1000)); shot("power"); pump(4.2); R("power mode goes to sleep", ed._pw["job"] is None and not ed._pw["live"]); app.cfg["power_mode"] = False
# xray
py = g["find_python"](app.cfg)
for en, a, c in g["XRAY_SAMPLES"]:
    r = g["xray_run"](py, c); R("xray " + en, r["steps"] and not r["err"] and r["out"].strip(), "%d steps, out=%s" % (len(r["steps"]), r["out"].strip()))
r = g["xray_run"](py, "n = int(input('n? '))\nprint(10 // n)\n", "0"); R("xray input + error", r["err"] and r["err"][0] == 2 and "ZeroDivision" in r["err"][1] and "n? 0" in r["out"], r["err"])
r = g["xray_run"](py, "x = 0\nwhile True:\n    x += 1\n"); R("xray endless loop stops", r["full"] and len(r["steps"]) == 3000)
try: g["xray_run"](py, "import time\ntime.sleep(99)", timeout=2); R("xray timeout", False)
except RuntimeError as e: R("xray timeout", True, e)
x = g["XRayWindow"](app, g["XRAY_SAMPLES"][0][2], "sort"); pump(8, lambda: x.res); x.go(41); pump(.6); x.paint(); shot("xray"); x.use(g["XRAY_SAMPLES"][3][2], "q"); pump(8, lambda: x.res and not x.busy); x.go(60); pump(.5); shot("xray2")
x.use(g["XRAY_SAMPLES"][5][2], "bfs"); pump(.2); pump(8, lambda: not x.busy); x.go(70); pump(.5); shot("xray3"); x.toggle(); i0 = x.i; pump(1.2); R("xray plays", x.i > i0); x.w.destroy()
# agent with a scripted model: first answer is broken, the second one works
A = g["agent_parse"]; r = A("PLAN: p\nFILE: ../evil.py\n```\nx\n```\nFILE: C:/a.py\n```\nx\n```\n**FILE: `ok/main.py`**\n```python\nprint(1)\n```\nRUN: ok/main.py"); R("agent drops unsafe paths", list(r["files"]) == ["ok/main.py"] and r["run"] == "ok/main.py", r)
answers = ["PLAN: A small counter\nFILE: main.py\n```python\nimport helper\nprint(helper.add(1, 2) + undefined_name)\n```\nFILE: helper.py\n```python\ndef add(a, b):\n    return a + b\n```\nRUN: main.py",
           "PLAN: Removed the unknown name\nFILE: main.py\n```python\nimport helper\nprint('sum', helper.add(1, 2))\n```\nRUN: main.py"]; prompts = []
def fake(system, msgs, on_delta=None, on_done=None, on_error=None, max_tokens=0, chat=False):
    prompts.append(msgs[-1]["content"]); on_delta(answers.pop(0)); app.root.after(30, on_done); return 1
real = app.ai_request; app.ai_request = fake; app.open_agent(); ag = app._agent; pump(.5); ag.inp.insert("1.0", "small counter"); ag.start(); pump(3, lambda: getattr(ag, "new", None)); pump(.2)
R("agent writes nothing before you agree", ag.folder is None and not os.path.exists(ag.base())); shot("agent1"); ag.apply(); pump(15, lambda: not answers and not ag.busy); pump(.3); shot("agent2")
R("agent fixes its own error", ag.files and "undefined_name" in prompts[-1] and "NameError" in prompts[-1] and "sum 3" in ag.log.get("1.0", "end"), ag.folder)
f = ag.folder; ag.undo(); R("agent undo", not os.path.exists(f + "/main.py")); ag.close(); app.ai_request = real
R("agent: a program that never prints still counts", g["agent_try"](py, (open(TD + "/w1.py", "w").write("import time\ntime.sleep(60)"), TD)[1], "w1.py", 1)[0] == "alive")
R("agent: input program", g["agent_try"](py, (open(TD + "/w2.py", "w").write("input('x')"), TD)[1], "w2.py", 5)[0] == "input")
# studio
app.switch_to(app.editors[2]); app.open_studio(); p = H + "/.legend_studio/studio.html"; R("studio page", os.path.isfile(p) and "__DATA__" not in open(p, encoding="utf-8").read(), opened[-1]); shutil.copy(p, "shots/studio.html")
# stats
now = time.time(); st = app._st()
for k in range(150):
    if k % 3 or k < 9: st["days"][time.strftime("%Y-%m-%d", time.localtime(now - k * 86400))] = {"s": (k * 977) % 7200 + 60, "r": k % 9}
st["langs"].update(python=90000, cpp=30000, js=12000); app._check_ach(); pump(.3); app.open_stats(); pump(1); shot("stats")
t = g["stat_totals"](st); R("stats", t["streak"] == 9 or t["streak"] > 8, {k: t[k] for k in ("streak", "level", "xp", "runs")})
m = g["merge_stats"]({"days": {"a": {"s": 5}}, "n": {"x": 3}, "ach": {"q": "2026-01-02"}}, {"days": {"a": {"s": 9, "r": 1}}, "n": {"x": 1, "y": 2}, "ach": {"q": "2026-01-01"}}); R("stats join", m["days"]["a"] == {"s": 9, "r": 1} and m["n"] == {"x": 3, "y": 2} and m["ach"]["q"] == "2026-01-01", m)
R("every command in the palette is callable", all(callable(c[2]) for c in g["build_commands"](app)), len(g["build_commands"](app)))
app.open_settings("Editor"); pump(.5); shot("settings")
R("no hidden errors", not errs, errs)

for f_, want in ((g["move_to_trash"], True),):
    p = H + "/bin me.txt"; open(p, "w").write("x"); R("goes to the trash", f_(p) and not os.path.exists(p))
g["set_lang"]({"ui_lang": "ar"}); app.cfg["ui_lang"] = "ar"
app.stats_w = None; app.show_home(); pump(1.5); app._whats_new(True); pump(1.2); shot("ar_news"); app._esc(); pump(1.5); shot("ar_home"); app.settings_win.close(); app.open_stats(); pump(1.2); shot("ar_stats"); app._stats_w.destroy()
ed = app.add_editor(None, "names = ['سارة', 'علي']\nfor n in names\n    print(n)\n", "python"); pump(1.5); shot("ar_lens")
x = g["XRayWindow"](app, g["XRAY_SAMPLES"][3][2], "quick.py"); pump(9, lambda: x.res); x.go(60); pump(1); shot("ar_xray"); x.w.destroy()
app.open_agent(); pump(1.2); shot("ar_agent"); app._agent.close(); app.open_studio(); shutil.copy(p if False else H + "/.legend_studio/studio.html", "shots/studio_ar.html")
R("no hidden errors in Arabic", not errs, errs)
print("%d/%d" % (sum(res), len(res))); sys.stdout.flush(); os._exit(0 if all(res) else 1)
