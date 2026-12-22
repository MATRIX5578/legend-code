import os, json, time, threading, hashlib, shutil
import sys, tempfile; sys.stdout.reconfigure(encoding="utf-8"); H = os.path.join(tempfile.gettempdir(), "cl_home").replace("\\", "/"); shutil.rmtree(H, ignore_errors=True); os.makedirs(H); os.environ["HOME"] = os.environ["USERPROFILE"] = H
g = {"__name__": "lc", "__file__": os.path.abspath("tests/legend_code_main.py")}; exec(compile(open("tests/legend_code_main.py", encoding="utf-8").read(), "lc", "exec"), g)
C = g["Cloud"].__new__(g["Cloud"]); C.lock = threading.Lock(); C.app = None
state = {"valid": "new", "refresh": "ok", "log": []}; files = {}
def fake(method, url, data, h, timeout=20):
    path = url.split(".co", 1)[1]; state["log"].append(method + " " + path[:60])
    if "grant_type=refresh_token" in path:
        if state["refresh"] == "ok": return 200, json.dumps({"access_token": "new", "refresh_token": "r2", "expires_in": 3600, "user": {"id": "u"}}).encode()
        if state["refresh"] == "net": raise OSError("offline")
        return 400, b'{"error_description":"Invalid Refresh Token"}'
    if h["Authorization"] != "Bearer " + state["valid"]: return 401, b'{"message":"JWT expired"}'
    if "user_files" in path:
        if method == "GET": return 200, json.dumps([dict(path=k, content=v, updated_at="2030-01-01T00:00:00Z") for k, v in files.items()]).encode()
        if method == "POST":
            for r in json.loads(data): files[r["path"]] = r["content"]
        if method == "DELETE": files.pop(g["urllib"].parse.unquote(path.split("path=eq.")[1]), None)
        return 200, b""
    return 200, b"[]"
g["_pooled_request"] = fake
bad_ = []
def R(n, ok, i=""): ok or bad_.append(n); print("PASS" if ok else "FAIL", n, i)
C.s = {"access_token": "old", "refresh_token": "r1", "expires_at": time.time() + 3000, "uid": "u"}
R("401 renews and repeats", C._http("GET", "/rest/v1/x") == [] and C.s["access_token"] == "new")
C.s.update(access_token="old", expires_at=time.time() + 3000); state["refresh"] = "net"
try: C._http("GET", "/rest/v1/x")
except g["CloudError"] as e: pass
R("network trouble keeps you signed in", C.signed_in())
state["refresh"] = "bad"
try: C._http("GET", "/rest/v1/x")
except g["CloudError"] as e: pass
R("a revoked sign-in signs out", not C.signed_in())
state["refresh"] = "ok"; C.s = {"access_token": "new", "refresh_token": "r1", "expires_at": time.time() + 3000, "uid": "u"}
D = g["CLOUD_DIR"]; os.makedirs(D); open(D + "/a.py", "w").write("1"); open(D + "/b.py", "w").write("2")
work = H + "/mine.py"; open(work, "w").write("3"); extra = {"Work/mine.py": ("3", 1, work)}
C.push({}, extra=extra); R("push sends all", set(files) == {"a.py", "b.py", "Work/mine.py"}, sorted(files))
C.pull(); R("no copy of my own open file", not os.path.exists(D + "/Work/mine.py"))
os.remove(D + "/a.py"); C.push({}, extra={}); R("deleted file leaves the account, closed work file stays", set(files) == {"b.py", "Work/mine.py"}, sorted(files))
C.pull(); R("deleted file does not come back", not os.path.exists(D + "/a.py"))
shutil.rmtree(D); os.makedirs(D); C.push({}, extra={}); R("an emptied folder deletes nothing", set(files) == {"b.py", "Work/mine.py"}); C.pull(); R("and is filled again", open(D + "/b.py").read() == "2")
files["C:/evil.bat"] = "x"; files["..\\up.py"] = "x"; C.pull(); R("bad paths are ignored", not os.path.exists(H + "/up.py") and sorted(os.listdir(D)) == ["b.py"], os.listdir(D))
sys.exit(1 if bad_ else 0)
