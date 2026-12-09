import os, subprocess, time, tkinter as tk
out = os.environ["LEGEND_SHOTS_OUT"]
def shot(n):
    app.root.update(); time.sleep(0.5); app.root.update()
    r = subprocess.run(["screencapture", "-x", "-R0,0,700,420", os.path.join(out, n + ".png")], capture_output=True, text=True)
    print("shot", n, r.returncode, flush=True)
orig_show, orig_aa, orig_attr = ns["show_window"], ns["aa_round_rect"], tk.Wm.wm_attributes
def show_upd(w, x, y, dy=-8, ms=150):
    orig_show(w, x, y, dy, ms); w.update_idletasks(); w.update()
def aa_plain(c, x1, y1, x2, y2, r, fill, line=None, lw=1, n=None, grad=None, rim=None, tag=None):
    c.create_rectangle(x1, y1, x2, y2, fill=fill, outline=line or "", tags=(tag,) if tag else ())
def attr_no_top(self, *a, **k):
    if a and a[0] in ("-topmost",): return None
    return orig_attr(self, *a, **k)
variants = [("v1-default", {}), ("v2-update", {"show_window": show_upd}), ("v3-plainrect", {"aa_round_rect": aa_plain}),
            ("v4-notopmost", {"_attr": attr_no_top})]
def run():
    try:
        app.root.geometry("1100x700+0+0"); app.root.update(); time.sleep(1)
        for name, patch in variants:
            ns["show_window"], ns["aa_round_rect"] = orig_show, orig_aa
            tk.Wm.wm_attributes = tk.Wm.attributes = orig_attr
            for k, v in patch.items():
                if k == "_attr": tk.Wm.wm_attributes = tk.Wm.attributes = v
                else: ns[k] = v
            app.close_popup(); app.root.update()
            app.open_menu("File", app.menu_chips["File"]); shot(name)
    except Exception:
        import traceback; open(os.path.join(out, "error.txt"), "w").write(traceback.format_exc())
    open(os.path.join(out, "OK"), "w").write("ok"); app.root.after(300, app.on_quit)
app.root.after(2500, run)
