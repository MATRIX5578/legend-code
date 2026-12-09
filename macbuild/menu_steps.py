import os, subprocess, time
out = os.environ["LEGEND_SHOTS_OUT"]
def shot(n):
    for _ in range(25): app.root.update(); time.sleep(0.02)
    subprocess.run(["screencapture", "-x", "-R0,0,700,420", os.path.join(out, n + ".png")])
def run():
    try:
        app.root.geometry("1100x700+0+0"); app.root.update(); time.sleep(1)
        app.open_menu("AI", app.menu_chips["AI"]); shot("1-open")
        p = app.popup
        for i in (2, 4, 6):
            y = p.rows[i]["y"] + 10
            p.cv.event_generate("<Motion>", x=40, y=y, warp=True)
            shot("2-row%d" % i)
    except Exception:
        import traceback; open(os.path.join(out, "error.txt"), "w").write(traceback.format_exc())
    open(os.path.join(out, "OK"), "w").write("ok"); app.root.after(300, app.on_quit)
app.root.after(2500, run)
