# Perf probe run inside the app on the CI Mac: frame times while scrolling, typing and animating.
import os, time, json
out = os.environ["LEGEND_SHOTS_OUT"]; ns_ = ns; A = ns_["ANIM"][0]; R = {}
orig = A._tick
ticks = []
def tick():
    t0 = time.perf_counter(); orig(); ticks.append(time.perf_counter() - t0)
A._tick = tick
def measure(name, fn, secs=2.0):
    del ticks[:]; t0 = time.perf_counter(); fn()
    end = time.perf_counter() + secs
    while time.perf_counter() < end:
        app.root.update(); time.sleep(0.002)
    wall = time.perf_counter() - t0
    R[name] = dict(frames=len(ticks), fps=round(len(ticks) / wall, 1), avg_ms=round(1000 * sum(ticks) / max(1, len(ticks)), 2), max_ms=round(1000 * max(ticks or [0]), 1))
def typing():
    t = app.cur.text; t0 = time.perf_counter()
    for ch in "for i in range(10):\n    print(i * 2)\n" * 8:
        t.event_generate("<Key>", keysym=ch if ch.isalnum() else "space") if False else t.insert("insert", ch); app.root.update()
    R["typing_ms_per_char"] = round(1000 * (time.perf_counter() - t0) / (37 * 8), 2)
def scroll():
    t = app.cur.text
    for _ in range(12): t.event_generate("<MouseWheel>", delta=-120, x=40, y=40)
def run():
    try:
        measure("home_intro", lambda: app.show_home(), 2.5)
        app.new_from_template([k for k in ns_["TEMPLATES"] if "Platformer" in k][0]); app.root.update()
        measure("scroll", scroll, 2.0)
        app.cfg["smooth_scroll"] = False; app.root.update(); t = app.cur.text; t.yview_moveto(0); app.root.update()
        t0 = time.perf_counter()
        for _ in range(12): t.event_generate("<MouseWheel>", delta=-120, x=40, y=40); app.root.update()
        R["native_scroll_ms_per_notch"] = round(1000 * (time.perf_counter() - t0) / 12, 2)
        t0 = time.perf_counter(); typing(); R["typing_total_s"] = round(time.perf_counter() - t0, 2)
        measure("menu", lambda: app.open_menu("File", app.menu_chips["File"]), 1.0); app.close_popup()
        t0 = time.perf_counter(); app.open_settings("Appearance"); app.root.update(); R["settings_open_s"] = round(time.perf_counter() - t0, 2)
        R["tk"] = str(app.root.tk.call("info", "patchlevel"))
    except Exception as e:
        R["error"] = repr(e)
    open(os.path.join(out, "perf.json"), "w").write(json.dumps(R, indent=1)); open(os.path.join(out, "OK"), "w").write("ok")
    app.root.after(200, app.on_quit)
app.root.after(500, run)
