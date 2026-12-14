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
def quick_open():
    import tempfile
    d = tempfile.mkdtemp(prefix="lc-qo-")
    for rel in ("main.py", "game/helper_tools.py", "game/data.json", "node_modules/skip.js", "pic.png"):
        os.makedirs(os.path.dirname(os.path.join(d, rel)) or d, exist_ok=True)
        open(os.path.join(d, rel), "w").write("x = 1\n")
    app.cfg["folder"] = d; app.explorer.set_root(d); app.root.update()
    app.quick_open(); app.root.update()
    pal = app.popup
    assert isinstance(pal, ns["CommandPalette"]) and pal.match, pal
    rels = [r[3] for r in pal.cmds]
    assert "game/helper_tools.py" in rels and "main.py" in rels and not any("node_modules" in r for r in rels) and "pic.png" not in rels, rels
    pal.var.set("helpr"); app.root.update()
    assert pal.shown and pal.shown[0][3] == "game/helper_tools.py", [c[3] for c in pal.shown]
    pal.run(); app.root.update(); app.root.after(80); app.root.update()
    assert app.cur and app.cur.path and app.cur.path.endswith("helper_tools.py"), getattr(app.cur, "path", None)
    note("quick open -> %s (%d files)" % (os.path.relpath(app.cur.path, d), len(pal.cmds)))
def help_menu():
    app.open_menu("Help", app.menu_chips["Help"]); app.root.update()
    labels = [i[0] for i in app.menu_items("Help") if i]
    assert labels.count("About Legend Code") == 1, labels
    app.close_popup()
def symbols():
    app.goto_symbol(); app.root.update()
    pal = app.popup
    assert isinstance(pal, ns["CommandPalette"]) and pal.raw and pal.cmds, pal
    name = pal.cmds[-1][0]
    want = [ln for n, k, ln in ns["find_symbols"](app.cur.text.get("1.0", "end-1c"), app.cur.lang) if n == name][0]
    pal.var.set(name); app.root.update()
    pal.run(); app.root.update(); app.root.after(60); app.root.update()
    import time; time.sleep(.1); app.root.update()
    line = int(app.cur.text.index("insert").split(".")[0])
    assert line == want, (name, line, want)
    note("symbol %s -> line %d (%d symbols)" % (name, line, len(pal.cmds)))
steps = [
    ("home", lambda: app.show_home()),
    ("template", lambda: app.new_from_template([k for k in ns["TEMPLATES"] if "Snake" in k][0])),
    ("go to symbol", symbols),
    ("quick open", quick_open),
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
