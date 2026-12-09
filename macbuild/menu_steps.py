import os, subprocess, time
out = os.environ["LEGEND_SHOTS_OUT"]
def shot(n):
    app.root.update(); time.sleep(0.5); app.root.update()
    subprocess.run(["screencapture", "-x", "-R0,0,700,420", os.path.join(out, n + ".png")])
def run():
    try:
        app.root.geometry("1100x700+0+0"); app.root.update(); time.sleep(1)
        app.open_menu("File", app.menu_chips["File"]); shot("1-file")
        app._menu_hover("Edit", app.menu_chips["Edit"]); shot("2-switch-edit")
        app.close_popup(); app.open_menu("Tools", app.menu_chips["Tools"]); shot("3-tools")
        app.close_popup(); app.open_menu("View", app.menu_chips["View"]); shot("4-view")
    except Exception:
        import traceback; open(os.path.join(out, "error.txt"), "w").write(traceback.format_exc())
    open(os.path.join(out, "OK"), "w").write("ok"); app.root.after(300, app.on_quit)
app.root.after(2500, run)
