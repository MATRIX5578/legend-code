# CI: build each Legend Engine template + a scripted project, then let the game play itself and check the result.
import json, os, subprocess, sys, tempfile
src = open(os.path.join(os.path.dirname(__file__), "legend_code_main.py"), encoding="utf-8").read()
g = {"__name__": "lc_ci"}
exec(compile(src, "legend_code_main.py", "exec"), g)
ok = True
for kind in ("platformer", "topdown", "empty", "scripted", "features", "maze3d", "sheets"):
    d = tempfile.mkdtemp()
    for sub in ("scenes", "scripts", "assets", ".legend"):
        os.makedirs(os.path.join(d, sub))
    scene = g["engine_template"]("platformer" if kind in ("scripted", "features", "sheets") else kind)
    if kind == "sheets":                                          # a 4-frame sprite sheet on the player and the coins
        import pygame
        sh = pygame.Surface((64, 16), pygame.SRCALPHA)
        for i in range(4):
            sh.fill((60 * i, 200, 255 - 60 * i, 255), (i * 16, 0, 16, 16))
        pygame.image.save(sh, os.path.join(d, "assets", "sheet.png"))
        for n in scene["nodes"]:
            if n["type"] in ("Player", "Coin"):
                n["image"] = "assets/sheet.png"; n["props"]["frames"] = 4; n["props"]["fps"] = 10
    if kind == "features":
        T = g["ENGINE_TYPES"]
        def node(t, x, y, **p):
            d = T[t]; scene["nodes"].append(dict(id=900 + len(scene["nodes"]), type=t, name=t, x=x, y=y, w=d["w"], h=d["h"], color=d["color"], props=dict(d["props"], **p)))
        node("Pickup", 160, 440, kind="life"); node("Pickup", 200, 440, kind="key"); node("Checkpoint", 240, 424)
        node("Bouncer", 300, 448); node("Hazard", 1000, 456); node("Door", 1400, 416); node("Enemy", 700, 300, fly=True, gravity=False)
        open(os.path.join(d, "assets", "x.png"), "wb").write(b"")   # broken image must not crash
        scene["nodes"][0]["image"] = "assets/x.png"; scene["nodes"][0]["props"]["tile"] = 32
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
        if kind in ("platformer", "sheets") and res["player"][0] < 300:
            print("player did not move right"); ok = False
        if kind == "scripted" and res["vars"].get("t", 0) < 100:
            print("script on_update did not run"); ok = False
sys.exit(0 if ok else 1)
