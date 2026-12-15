import os, subprocess, time
out = os.environ["LEGEND_SHOTS_OUT"]
MOUSE = os.environ["MOUSE_BIN"]
import tkinter as tk
def pump(s):
    end = time.time() + s
    while time.time() < end: app.root.update(); time.sleep(0.01)
def shot(n):
    pump(0.4); subprocess.run(["screencapture", "-x", os.path.join(out, n + ".png")])
def mouse(act, x, y):
    subprocess.run([MOUSE, act, str(int(x)), str(int(y))]); pump(0.4)
def tops():
    res = []
    def walk(w):
        for c in w.winfo_children():
            if isinstance(c, tk.Toplevel):
                try: res.append("%s:%s:%dx%d+%d+%d" % (c.winfo_class(), c.winfo_viewable(), c.winfo_width(), c.winfo_height(), c.winfo_rootx(), c.winfo_rooty()))
                except tk.TclError: pass
            walk(c)
    walk(app.root); return res
def st(tag): print(tag, "| popup:", app.popup is not None, "| toplevels:", tops(), flush=True)
def run():
    try:
        app.root.geometry("1100x700+0+0"); pump(1.0)
        subprocess.run(["osascript", "-e", 'tell application "System Events" to set frontmost of (first process whose unix id is %d) to true' % os.getpid()]); pump(1.0)
        _orig = app.open_menu
        def _om(n, c):
            print("open_menu", n, "popup before:", app.popup is not None, flush=True); r = _orig(n, c); print("  after:", app.popup is not None, flush=True); return r
        app.open_menu = _om
        ed = app.cur.text if app.cur else app.root
        ex, ey = ed.winfo_rootx() + 700, ed.winfo_rooty() + 300
        st("start")
        chip = app.menu_chips["File"]
        mouse("move", chip.winfo_rootx() + 10, chip.winfo_rooty() + 8); pump(0.6); st("A hover File"); shot("a1")
        mouse("move", ex, ey); pump(1.0); st("A moved away"); shot("a2")
        chip = app.menu_chips["View"]
        mouse("move", chip.winfo_rootx() + 10, chip.winfo_rooty() + 8); pump(0.1); mouse("click", chip.winfo_rootx() + 10, chip.winfo_rooty() + 8); pump(0.6); st("B clicked View")
        mouse("move", ex, ey); pump(1.0); st("B moved away")
        mouse("click", ex, ey); pump(0.8); st("B clicked editor"); shot("b")
        mouse("click", chip.winfo_rootx() + 10, chip.winfo_rooty() + 8); pump(0.6); st("C clicked View")
        subprocess.run(["osascript", "-e", 'tell application "Finder" to activate']); pump(1.5); st("C other app active"); shot("c")
        subprocess.run(["osascript", "-e", 'tell application "System Events" to set frontmost of (first process whose unix id is %d) to true' % os.getpid()]); pump(1.0)
        # tooltip on a topbar icon
        b = [w for w in app.root.winfo_children()]
        app.toast("Toast test", "info", 2000); pump(0.5); st("D toast shown")
        pump(3.0); st("D toast after 3.5s"); shot("d")
    except Exception:
        import traceback; open(os.path.join(out, "error.txt"), "w").write(traceback.format_exc())
    open(os.path.join(out, "OK"), "w").write("ok"); app.root.after(300, app.on_quit)
app.root.after(3000, run)
