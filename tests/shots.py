# Screenshots for the README: the real app on a real Windows desktop. Progress numbers in the "progress" picture are sample data.
import os, sys, json, time, tempfile, random, shutil, tkinter as tk
from PIL import ImageGrab
H = os.path.join(tempfile.gettempdir(), "shot_home"); shutil.rmtree(H, ignore_errors=True); os.makedirs(H + "/Documents"); os.makedirs("shots", exist_ok=True)
os.environ.update(HOME=H, USERPROFILE=H, LEGEND_NOBOOT="1")
json.dump({"user_name": "Hassan", "name_asked": True, "greeting": False, "account_choice": "guest", "whatsnew_seen": 45, "tour_done": True, "daily_nudged": time.strftime("%Y-%m-%d"), "recent_files": ["x"],
           "shortcut_offered": True, "geometry": "1900x980+0+0", "maximized": True}, open(H + "/.legend_ide.json", "w"))
sys.argv = ["x"]; g = {"__name__": "lc", "__file__": os.path.abspath("tests/legend_code_main.py")}
exec(compile(open("tests/legend_code_main.py", encoding="utf-8").read(), "lc", "exec"), g)
open(g["NEWS_PATH"], "w").write(g["NEWS_ID"])
g["App"]._check_announcement = lambda self: None
app = g["App"](); app._offer_shortcut = lambda: None
def pump(s, until=None):
    t = time.time()
    while time.time() - t < s:
        app.root.update(); time.sleep(.004)
        if until and until(): return
def shot(n, w=None):
    pump(.4); app.root.update(); im = ImageGrab.grab(); w = w or app.root
    if w is not None:
        x, y = w.winfo_rootx(), w.winfo_rooty(); im = im.crop((x, y, x + w.winfo_width(), y + w.winfo_height()))
    im.convert("RGB").save("shots/%s.jpg" % n, quality=88)
def quiet():
    for f in list(getattr(app.toasts, "items", [])):
        try: app.toasts.dismiss(f["f"] if isinstance(f, dict) else f)
        except Exception: pass
pump(5); app.show_home(); pump(2); shot("home")
code = '''"""Student grades"""
from statistics import mean


def average(grades):
    total = 0
    for g in grades:
        total += g
    return totl / len(grades)


def letter(score):
    if score >= 90:
        return "A"
    elif score >= 80:
        return "B"
    return "C"


students = {"Sara": [95, 88, 92], "Ali": [78, 85, 90], "Noura": [99, 97, 100]}

for name, grades in students.items():
    score = average(grades)
    print(f"{name}: {score:.1f} ({letter(score)})")
'''
d = H + "/Documents/school"; os.makedirs(d); open(d + "/grades.py", "w", encoding="utf-8").write(code); open(d + "/notes.md", "w").write("# Notes\n"); open(d + "/index.html", "w").write(g["HTML_START"])
app.explorer.set_root(d); app.cfg["folder"] = d; ed = app.open_file(d + "/grades.py"); pump(2); app.run_current(); pump(6, lambda: not app.runner.running); pump(1.5); quiet(); pump(8); shot("errors")
x = g["XRayWindow"](app, g["XRAY_SAMPLES"][3][2], "quick_sort.py"); x.w.geometry("1360x820+200+80"); pump(9, lambda: x.res); x.go(47); pump(8); shot("xray", x.w); x.w.destroy()
app.open_agent(); app._agent.w.geometry("900x640+300+120"); app._agent.inp.insert("1.0", "A quiz game about Saudi cities with a score at the end"); pump(1.5); shot("agent", app._agent.w); app._agent.close()
random.seed(4); st = app._st(); now = time.time()
for k in range(182):
    if random.random() < .72 or k < 12: st["days"][time.strftime("%Y-%m-%d", time.localtime(now - k * 86400))] = {"s": random.choice((400, 1500, 2600, 5000, 7600)), "r": random.randint(1, 14)}
st["langs"].update(python=210000, cpp=90000, html=30000, js=22000); st["n"].update(xray=3, studio=2, fixed=14, combo=130); app._check_ach(); app.open_stats(); app._stats_w.geometry("860x880+300+40"); pump(1.5); shot("progress", app._stats_w); app._stats_w.destroy()
app.cfg["power_mode"] = True; ed.goto(9, 30); ed.text.focus_force(); pump(.5)
for i in range(130): app.power_hit(ed); app.root.update(); time.sleep(.012)
shot("power"); app.cfg["power_mode"] = False
app.switch_to(ed); ed.text.tag_add("sel", "12.0", "17.end"); g["webbrowser"].open = lambda u: None; app.open_studio(); ed.text.tag_remove("sel", "1.0", "end"); shutil.copy(H + "/.legend_studio/studio.html", "shots/studio.html")
x = g["XRayWindow"](app, g["XRAY_SAMPLES"][0][2], "bubble_sort.py"); x.w.geometry("1100x640+200+80"); pump(9, lambda: x.res); pump(1); fr = []
for i in range(0, len(x.res["steps"]), 1):
    x.go(i); app.root.update(); time.sleep(.03); app.root.update()
    a, b = x.w.winfo_rootx(), x.w.winfo_rooty(); fr.append(ImageGrab.grab((a, b, a + x.w.winfo_width(), b + x.w.winfo_height())).convert("RGB").resize((880, 512)).quantize(48))
fr[0].save("shots/xray.gif", save_all=True, append_images=fr[1:] + [fr[-1]] * 8, duration=170, loop=0, optimize=False); x.w.destroy()
g["set_lang"]({"ui_lang": "ar"}); app.cfg["ui_lang"] = "ar"
app._whats_new(True); pump(1.5); shot("ar_news"); app._esc(); pump(6); app.show_home(); pump(2); shot("ar_home")
x = g["XRayWindow"](app, g["XRAY_SAMPLES"][0][2], "sort.py"); x.w.geometry("1360x820+200+80"); pump(9, lambda: x.res); x.go(41); pump(1); shot("ar_xray", x.w); x.w.destroy()
app.open_agent(); app._agent.w.geometry("900x640+300+120"); pump(1.5); shot("ar_agent", app._agent.w); app._agent.close()
app.open_stats(); pump(1.2); shot("ar_progress", app._stats_w); app._stats_w.destroy()
ed.text.edit_undo() if False else None; app.switch_to(ed); pump(1.5); ed.text.insert("end", "for n in students\n"); pump(2.5); ed.text.see("end"); pump(1); shot("ar_errors")
print("done", flush=True); os._exit(0)
