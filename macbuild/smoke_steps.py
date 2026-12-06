# run inside the app on the CI Mac: open things, take a screenshot, quit
import os, subprocess
out = os.environ["LEGEND_SHOTS_OUT"]
def shot(n):
    app.root.update(); subprocess.run(["screencapture", "-x", os.path.join(out, n + ".png")])
steps = [lambda: shot("1-start"), lambda: app.new_from_template([k for k in ns["TEMPLATES"] if "Snake" in k][0]),
         lambda: app.show_ai(True), lambda: shot("2-editor"),
         lambda: open(os.path.join(out, "OK"), "w").write("ok"), lambda: app.on_quit()]
def run(i=0):
    if i < len(steps):
        try: steps[i]()
        except Exception as e: open(os.path.join(out, "error.txt"), "a").write("%d %r\n" % (i, e))
        app.root.after(2500, run, i + 1)
run()
