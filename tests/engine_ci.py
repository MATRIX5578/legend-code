# CI: build each Legend Engine template + a scripted project, then let the game play itself and check the result.
import json, os, subprocess, sys, tempfile
src = open(os.path.join(os.path.dirname(__file__), "legend_code_main.py"), encoding="utf-8").read()
g = {"__name__": "lc_ci"}
exec(compile(src, "legend_code_main.py", "exec"), g)
ok = True
for kind in ("platformer", "topdown", "empty", "scripted"):
    d = tempfile.mkdtemp()
    for sub in ("scenes", "scripts", "assets", ".legend"):
        os.makedirs(os.path.join(d, sub))
    scene = g["engine_template"]("platformer" if kind == "scripted" else kind)
    if kind == "scripted":
        pl = next(n for n in scene["nodes"] if n["type"] == "Player")
        pl["script"] = "scripts/player.py"
        open(os.path.join(d, "scripts", "player.py"), "w").write(g["SCRIPT_TEMPLATE"].format(name="Player").replace(
            "def on_update(self, game, dt):\n    pass", "def on_update(self, game, dt):\n    game.vars['t'] = game.vars.get('t', 0) + 1"))
    json.dump(dict(name=kind, width=960, height=540, main_scene="main"), open(os.path.join(d, "project.lgame"), "w"))
    json.dump(scene, open(os.path.join(d, "scenes", "main.json"), "w"))
    open(os.path.join(d, ".legend", "runtime.py"), "w").write(g["ENGINE_RUNTIME"])
    env = dict(os.environ, SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", LEGEND_AUTOPLAY="600", PYGAME_HIDE_SUPPORT_PROMPT="1")
    r = subprocess.run([sys.executable, os.path.join(d, ".legend", "runtime.py"), d], capture_output=True, text=True, env=env, timeout=120)
    out = r.stdout + r.stderr
    line = next((l for l in out.splitlines() if l.startswith("AUTOPLAY_DONE")), None)
    print("==", kind, "->", line or "NO RESULT")
    if "Traceback" in out or not line:
        ok = False
        print(out[-2000:])
    else:
        res = json.loads(line.split(" ", 1)[1])
        if kind == "platformer" and res["player"][0] < 300:
            print("player did not move right"); ok = False
        if kind == "scripted" and res["vars"].get("t", 0) < 500:
            print("script on_update did not run"); ok = False
sys.exit(0 if ok else 1)
