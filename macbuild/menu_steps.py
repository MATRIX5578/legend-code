import os, subprocess, time
out = os.environ["LEGEND_SHOTS_OUT"]
MOUSE = os.environ["MOUSE_BIN"]
def pump(s):
    end = time.time() + s
    while time.time() < end: app.root.update(); time.sleep(0.01)
def shot(n):
    pump(0.6); subprocess.run(["screencapture", "-x", "-R0,0,700,420", os.path.join(out, n + ".png")])
def mouse(act, x, y):
    subprocess.run([MOUSE, act, str(int(x)), str(int(y))]); pump(0.4)
def run():
    try:
        app.root.geometry("1100x700+0+0"); pump(1)
        chip = app.menu_chips["View"]
        mouse("click", chip.winfo_rootx() + 10, chip.winfo_rooty() + 8)
        pump(0.5); p = app.popup
        print("menu open:", bool(p), app.menu_name, flush=True)
        if p:
            for i in (2, 4):
                mouse("move", p.cv.winfo_rootx() + 60, p.cv.winfo_rooty() + p.rows[i]["y"] + 12)
                print("hover row", i, "-> sel", p.sel, "closed", p.closed, flush=True); shot("hover%d" % i)
            side0 = app.sidebar_visible if hasattr(app, "sidebar_visible") else None
            r = [k for k, rw in enumerate(p.rows) if "Sidebar" in str(rw["it"][0])][0]
            mouse("click", p.cv.winfo_rootx() + 60, p.cv.winfo_rooty() + p.rows[r]["y"] + 12); pump(0.8)
            print("clicked Toggle Sidebar; popup closed:", app.popup is None, "sidebar before/after:", side0, getattr(app, "sidebar_visible", None), flush=True)
            shot("after-click")
    except Exception:
        import traceback; open(os.path.join(out, "error.txt"), "w").write(traceback.format_exc())
    open(os.path.join(out, "OK"), "w").write("ok"); app.root.after(300, app.on_quit)
app.root.after(2500, run)
