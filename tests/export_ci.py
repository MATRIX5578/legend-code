# CI: export a small Python program and a Legend Engine game as stand-alone apps, then run them.
import json, os, subprocess, sys, tempfile, glob
src = open(os.path.join(os.path.dirname(__file__), "legend_code_main.py"), encoding="utf-8").read()
g = {"__name__": "lc_ci"}
exec(compile(src, "legend_code_main.py", "exec"), g)
out = tempfile.mkdtemp(prefix="apps_")
py = sys.executable
app = g["build_app"](py, "HelloLegend", "import sys\nname = sys.stdin.readline().strip()\nprint('hello', name, 'from an exported app')\n", out,
                     progress=print)
print("program ->", app)
exe = app if os.path.isfile(app) else os.path.join(app, "Contents", "MacOS", "HelloLegend")
r = subprocess.run([exe], input="Hassan\n", capture_output=True, text=True, timeout=120)
print("program output:", r.stdout.strip(), r.stderr[-300:])
assert "hello Hassan from an exported app" in r.stdout
d = tempfile.mkdtemp(prefix="game_")
for sub in ("scenes", "scripts", "assets"):
    os.makedirs(os.path.join(d, sub))
json.dump(dict(name="CI Game", width=960, height=540, main_scene="main"), open(os.path.join(d, "project.lgame"), "w"))
json.dump(g["engine_template"]("maze3d"), open(os.path.join(d, "scenes", "main.json"), "w"))
runtime = g["ENGINE_RUNTIME"].replace("PROJ = sys.argv[1]", "PROJ = os.path.join(getattr(sys, '_MEIPASS', os.path.dirname(os.path.abspath(__file__))), 'project')", 1)
gapp = g["build_app"](py, "CIGame", runtime, out, data_dir=d, windowed=True, needs=["pygame-ce"], progress=print)
print("game ->", gapp)
gexe = gapp if os.path.isfile(gapp) else os.path.join(gapp, "Contents", "MacOS", "CIGame")
env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", LEGEND_AUTOPLAY="300")
r = subprocess.run([gexe], capture_output=True, text=True, timeout=180, env=env)
line = next((l for l in (r.stdout + r.stderr).splitlines() if l.startswith("AUTOPLAY_DONE")), None)
print("game ->", line, (r.stderr or "")[-600:] if not line else "")
assert line, "the exported game did not run"
print("EXPORT CI PASSED")
