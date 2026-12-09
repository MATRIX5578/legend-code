import tkinter as tk, subprocess, os, time
out = os.environ.get("OUT", "out"); os.makedirs(out, exist_ok=True)
r = tk.Tk(); r.geometry("900x500+0+40"); r.configure(bg="#202020"); r.update(); time.sleep(1)
def make(name, style=None, withdraw=True, topmost=False, alpha=False, transient=False, upd=True, x=40):
    w = tk.Toplevel(r)
    if withdraw: w.withdraw()
    if style == "override": w.wm_overrideredirect(True)
    elif style: r.tk.call("::tk::unsupported::MacWindowStyle", "style", w._w, style, "none")
    if transient: w.transient(r)
    if topmost: w.attributes("-topmost", True)
    if alpha: w.attributes("-alpha", 1.0)
    c = tk.Canvas(w, width=170, height=200, bg="#3050c0", highlightthickness=0); c.pack()
    c.create_rectangle(10, 10, 160, 60, fill="#f2b84b"); c.create_text(85, 120, text=name, fill="white", font=("Helvetica", 16, "bold"))
    w.geometry("+%d+%d" % (x, 120))
    if withdraw: w.deiconify()
    if upd: w.update_idletasks(); w.lift(); w.update()
    return w
cases = [("A over+wd", dict(style="override")), ("B over noWd", dict(style="override", withdraw=False)),
         ("C help", dict(style="help")), ("D over+top", dict(style="override", topmost=True)),
         ("E plain", dict(style="plain")), ("F over+trans", dict(style="override", transient=True)),
         ("G over noUpd", dict(style="override", upd=False))]
ws = []
for i, (n, kw) in enumerate(cases):
    ws.append(make(n, x=10 + (i % 4) * 220, **kw) if i < 4 else make(n, x=10 + (i % 4) * 220, **kw))
    r.update(); time.sleep(0.5)
    if i == 3:
        r.update(); time.sleep(1); subprocess.run(["screencapture", "-x", "-R0,0,900,360", os.path.join(out, "p1.png")])
        for w in ws: w.destroy()
        ws = []; r.update(); time.sleep(0.5)
r.update(); time.sleep(1); subprocess.run(["screencapture", "-x", "-R0,0,900,360", os.path.join(out, "p2.png")])
print("probe done", r.tk.call("info", "patchlevel"))
