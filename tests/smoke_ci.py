# Run inside the app by the PR check (LEGEND_SHOTS): open the main parts of the app one by one, then quit.
# Any step that raises is written to error.txt; the workflow also fails on anything in the crash log.
import os
out = os.environ["LEGEND_SHOTS_OUT"]
def note(t):
    open(os.path.join(out, "steps.txt"), "a", encoding="utf-8").write(t + "\n")
def whats_new():
    app._prev_build = ns["APP_BUILD"] - 1          # pretend we just updated
    app._whats_new_check()
    app.show_whats_new()
    app.root.update()
    app._whats_new_win.destroy()
def help_menu():
    app.open_menu("Help", app.menu_chips["Help"]); app.root.update()
    labels = [i[0] for i in app.menu_items("Help") if i]
    assert labels.count("About Legend Code") == 1, labels
    app.close_popup()
steps = [
    ("home", lambda: app.show_home()),
    ("template", lambda: app.new_from_template([k for k in ns["TEMPLATES"] if "Snake" in k][0])),
    ("assistant", lambda: app.show_ai(True)),
    ("settings", lambda: app.open_settings("Appearance")),
    ("help menu", help_menu),
    ("what's new", whats_new),
    ("arabic", lambda: (app.cfg.__setitem__("ui_lang", "ar"), ns["set_lang"](app.cfg), app.show_whats_new(), app.root.update(), app._whats_new_win.destroy())),
]
def run(i=0):
    if i < len(steps):
        name, fn = steps[i]
        try:
            fn(); app.root.update(); note("ok " + name)
        except Exception as e:
            open(os.path.join(out, "error.txt"), "a", encoding="utf-8").write("%s: %r\n" % (name, e))
        app.root.after(800, run, i + 1)
    else:
        open(os.path.join(out, "OK"), "w").write("ok")
        app.root.after(300, app.on_quit)
run()
