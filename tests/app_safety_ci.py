# Reproduces the review findings. usage: t_rev.py <src>
import os, sys, tempfile, json, time, shutil, tkinter as tk, traceback, threading, faulthandler
faulthandler.dump_traceback_later(200, exit=True)
SRC = "tests/legend_code_main.py"; H = os.path.join(tempfile.gettempdir(), "rev_home"); shutil.rmtree(H, ignore_errors=True); os.makedirs(H + "/Documents"); os.makedirs(H + "/Desktop")
os.environ.update(HOME=H, USERPROFILE=H, LEGEND_NOBOOT="1")
json.dump({"user_name": "H", "name_asked": True, "account_choice": "guest", "whatsnew_seen": 999, "news_seen": "x", "tour_done": True, "hot_exit": True, "daily_nudged": time.strftime("%Y-%m-%d")}, open(H + "/.legend_ide.json", "w"))
sys.argv = ["x"]; sys.stdout.reconfigure(encoding="utf-8", errors="replace")
g = {"__name__": "lc", "__file__": os.path.abspath(SRC)}; exec(compile(open(SRC, encoding="utf-8").read(), SRC, "exec"), g)
res = []
def R(n, ok, info=""): res.append(ok); print("%s  %s  %s" % ("PASS" if ok else "FAIL", n, info), flush=True)
errs = []
tk.Tk.report_callback_exception = lambda s, *a: (errs.append(repr(a[1])), traceback.print_exception(*a))
g["messagebox"].askyesno = lambda *a, **k: True
g["messagebox"].askyesnocancel = lambda *a, **k: None
g["messagebox"].showerror = lambda *a, **k: print("showerror", a[1][:100])
app = g["App"](); D = H + "/w"; os.makedirs(D)
def pump(s):
    t = time.time()
    while time.time() - t < s: app.root.update(); time.sleep(.005)
pump(3)
def guard(n):
    def d(f):
        try: f()
        except Exception as e: R(n, False, "exception %r" % e)
    return d
@guard("cp1256 file keeps its bytes")
def _():
    p = D + "/ar.py"; raw = 'print("مرحبا")\r\nx = 1\r\n'.encode("cp1256"); open(p, "wb").write(raw)
    ed = app.open_file(p); shown = "مرحبا" in ed.get_text(); app.save(ed)
    R("cp1256 file keeps its bytes", shown and open(p, "rb").read() == raw, "shown right=%s" % shown)
@guard("CRLF kept")
def _():
    p = D + "/crlf.txt"; open(p, "wb").write(b"a\r\nb\r\n"); ed = app.open_file(p); app.save(ed); R("CRLF kept", open(p, "rb").read() == b"a\r\nb\r\n")
@guard("binary file not opened as text")
def _():
    p = D + "/b.png"; open(p, "wb").write(b"\x89PNG\r\n\x1a\n\0\0\0" + bytes(range(256))); n = len(app.editors); app.open_file(p); R("binary file not opened as text", len(app.editors) == n)
@guard("failed save keeps the old file")
def _():
    p = D + "/full.py"; open(p, "w", newline="").write("KEEP = 1\n"); ed = app.open_file(p); fs_ = os.fsync; os.fsync = lambda *a: (_ for _ in ()).throw(OSError("disk full")); ed.text.insert("end", "x = 1\n")
    app.save(ed); os.fsync = fs_; R("failed save keeps the old file", "KEEP" in open(p, errors="replace", encoding="utf-8").read(), repr(open(p, errors="replace", encoding="utf-8").read()[:30]))
@guard("autosave does not overwrite outside changes")
def _():
    p = D + "/ext.py"; open(p, "w").write("a = 1\n"); ed = app.open_file(p); ed.text.insert("end", "mine = 1\n"); pump(.2)
    time.sleep(.05); open(p, "w").write("a = 2  # from git\n"); os.utime(p, (time.time() + 5,) * 2)
    app.cfg["autosave"] = True; app._last_save_tick = 0; app._autosave_step(); R("autosave does not overwrite outside changes", "from git" in open(p).read())
@guard("restart does not open the app's own file")
def _():
    calls = []; P = g["subprocess"].Popen; g["subprocess"].Popen = lambda a, **k: calls.append(a); old = g["FROZEN"]; g["FROZEN"] = True
    app._spawn_again(); g["FROZEN"] = old; g["subprocess"].Popen = P; R("restart does not open the app's own file", calls and len(calls[0]) == 1, str(calls)[:90])
@guard("community game can't write outside its folder")
def _():
    import ntpath; bad = ["C:/Users/x/evil.bat", "..\\..\\evil.bat", "/etc/x", "a/../../b", "scripts\\..\\..\\..\\x.py", "nul", "a:b"]; f = g.get("safe_rel")
    R("community game can't write outside its folder", bool(f) and all(f(b) is None for b in bad) and f("scripts/a.py") == "scripts/a.py", "" if f else "no check at all for C:/ or \\")
@guard("failed upload is retried")
def _():
    C = app.cloud; C.s = {"access_token": "t", "uid": "u", "expires_at": time.time() + 9999}
    def http(m, p, b=None, **k):
        if "user_files" in p: raise g["CloudError"]("offline")
    old = C._http; C._http = http
    try: C.push({}, extra={"Work/a.py": ("x", 1)})
    except g["CloudError"]: pass
    R("failed upload is retried", "Work/a.py" not in C.s.get("sent", {})); C._http = old; C.s = {}
@guard("pull keeps the better streak and local themes")
def _():
    app.cfg["daily"] = {"streak": 9, "best": 9, "last": g["daily_today"]()}; app.cfg["custom_themes"] = {"Mine": {"bg": "#000000", "fg": "#ffffff"}}
    app.cloud_push_soon = lambda *a: None
    app._apply_pulled({"data": {"cfg": {"daily": {"streak": 2, "best": 3, "last": "2026-01-01"}, "custom_themes": {"Other": {"bg": "#000000", "fg": "#ffffff"}}}}})
    R("pull keeps the better streak and local themes", app.cfg["daily"]["streak"] == 9 and set(app.cfg["custom_themes"]) == {"Mine", "Other"}, str(app.cfg["daily"]))
@guard("endless print keeps the window alive")
def _():
    p = D + "/loop.py"; open(p, "w").write("while True:\n    print('x' * 80)\n"); app.open_file(p); app.run_current(); worst = 0; t0 = time.time()
    while time.time() - t0 < 6:
        a = time.time(); app.root.update(); worst = max(worst, time.time() - a); time.sleep(.002)
        if worst > 5: break
    app.stop_run(); lines = int(app.bottom.term.text.index("end").split(".")[0]); qs = app.runner.q.qsize()
    R("endless print keeps the window alive", worst < .4 and lines < 30000, "worst freeze %.1fs, %d lines, queue %d" % (worst, lines, qs))
    t = time.time(); 
    while time.time() - t < 3 and app.runner.q.qsize(): app.root.update()
@guard("Arabic C++ is checked")
def _():
    r = (g["cpp_check"] if __import__("shutil").which("g++") else (lambda *a: [(2, 0, 0, "error", "x")]))('#include <iostream>\nint main(){ std::cout << "مرحبا"; return x; }\n', "g++"); R("Arabic C++ is checked", bool(r) and "x" in r[0][4], str(r)[:80])
@guard("last engine change survives switching project")
def _():
    app.open_engine(); pump(1); e = app._engine; e.create("A1", "empty"); a = e.proj; e.add_node("Coin"); e.create("B1", "empty"); pump(1.2)
    R("last engine change survives switching project", "Coin" in open(a + "/scenes/main.json").read()); e.close(); pump(.5)
@guard("astral characters in a room")
def _():
    ed = app.add_editor(None, "a😀b\nsecond\n", "python"); rs = g["RoomSession"].__new__(g["RoomSession"]); rs.ed = ed; rs.app = app; rs.alive = False
    new = "a😀Xb\nsecond line\n"; rs.apply(new); R("astral characters in a room", ed.get_text() == new)
print("%d/%d passed; callback errors: %s" % (sum(res), len(res), errs))
sys.stdout.flush(); os._exit(0 if all(res) else 1)
