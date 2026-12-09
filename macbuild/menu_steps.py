import os, subprocess, time
out = os.environ["LEGEND_SHOTS_OUT"]
def shot(n):
    app.root.update(); time.sleep(0.4); app.root.update()
    r = subprocess.run(["screencapture", "-x", "-R0,0,900,560", os.path.join(out, n + ".png")], capture_output=True, text=True)
    print("shot", n, r.returncode, r.stderr[:200], flush=True)
def run():
    try:
        app.root.geometry("1200x760+0+0"); app.root.update(); time.sleep(1)
        app.open_menu("File", app.menu_chips["File"]); shot("1-file")
        app.open_menu("Edit", app.menu_chips["Edit"]); shot("2-edit-after-file")
        app.close_popup(); app.open_menu("Tools", app.menu_chips["Tools"]); shot("3-tools")
        app.close_popup(); shot("4-closed")
    except Exception as e:
        import traceback
        open(os.path.join(out, "error.txt"), "w").write(traceback.format_exc())
    open(os.path.join(out, "OK"), "w").write("ok"); app.root.after(300, app.on_quit)
app.root.after(2500, run)
