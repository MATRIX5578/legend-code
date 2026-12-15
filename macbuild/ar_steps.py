import os, subprocess, time
out = os.environ["LEGEND_SHOTS_OUT"]
import tkinter as tk
def pump(s):
    end = time.time() + s
    while time.time() < end: app.root.update(); time.sleep(0.01)
def shot(n):
    pump(0.6); subprocess.run(["screencapture", "-x", os.path.join(out, n + ".png")])
def close_tops():
    for w in list(app.root.winfo_children()):
        if isinstance(w, tk.Toplevel):
            try: w.destroy()
            except tk.TclError: pass
    pump(0.3)
def run():
    try:
        app.root.geometry("1280x800+0+0"); pump(1.5)
        app.show_home(); shot("01_home")
        app._whats_new(True); shot("02_whatsnew")
        for w in app.root.winfo_children():
            if isinstance(w, tk.Frame) and w.winfo_manager() == "place": w.destroy()
        app.add_editor(None, "x = 1\npritn(x)\n", "python"); pump(1.0); shot("03_editor")
        app.open_menu("File", app.menu_chips["File"]); shot("04_file_menu"); app.close_popup()
        app.open_menu("Tools", app.menu_chips["Tools"]); shot("05_tools_menu"); app.close_popup()
        app.open_settings(); pump(1.0); shot("06_settings"); close_tops()
        app.open_academy(); pump(1.5); shot("07_academy"); close_tops()
        app.open_account(); pump(1.0); shot("08_account"); close_tops()
        app.open_daily(); pump(1.0); shot("09_daily"); close_tops()
        app.open_classroom(); pump(1.0); shot("10_classroom"); close_tops()
        app.open_theme_editor(); pump(1.0); shot("11_theme_editor"); close_tops()
        app.start_tour(); pump(0.8); shot("12_tour")
    except Exception:
        import traceback; open(os.path.join(out, "error.txt"), "w").write(traceback.format_exc())
    open(os.path.join(out, "OK"), "w").write("ok"); app.root.after(300, app.on_quit)
app.root.after(3000, run)
