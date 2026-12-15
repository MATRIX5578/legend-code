"""Live check of Legend Cloud against the real Supabase project baked into the app (run in GitHub Actions)."""
import os, sys, random, string, types
os.environ["HOME"] = os.path.abspath("ci_home"); os.makedirs(os.environ["HOME"], exist_ok=True)
g = {"__name__": "lc"}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), "main", "exec"), g)
assert g["SUPA_URL"] and g["SUPA_KEY"], "cloud keys missing"
dummy = types.SimpleNamespace(root=types.SimpleNamespace(after=lambda *a: None), cfg={})
tag = "".join(random.choice(string.ascii_lowercase) for _ in range(6))
A, B = g["Cloud"](dummy), g["Cloud"](dummy)
for c in (A, B):
    c._save = lambda: None
A.sign_up("legendci.%sa@gmail.com" % tag, "Ci-pass-%s1" % tag, "ci_%sa" % tag); print("A up", A.username)
B.sign_up("legendci.%sb@gmail.com" % tag, "Ci-pass-%s2" % tag, "ci_%sb" % tag); print("B up", B.username)
print("add:", A.add_friend(B.username))
fb = B.friends(); print("B sees", [(f["username"], f["status"], f["incoming"]) for f in fb])
B.accept_friend(fb[0]["id"])
assert A.friends()[0]["status"] == "accepted"
rid = A.create_room("CI room", "python"); A.invite(rid, B.uid)
rb = B.rooms(); print("B rooms", rb); assert rb and not rb[0]["accepted"]
B.accept_room(rid)
f = B.room_file(rid); print("file", f["path"], f["rev"])
ok = B._http("PATCH", "/rest/v1/room_files?room_id=eq.%s&path=eq.%s&rev=eq.%d" % (rid, f["path"], f["rev"]),
             {"content": f["content"] + "print('b')\n", "rev": f["rev"] + 1}, prefer="return=representation")
stale = A._http("PATCH", "/rest/v1/room_files?room_id=eq.%s&path=eq.%s&rev=eq.%d" % (rid, f["path"], f["rev"]),
                {"content": "x", "rev": f["rev"] + 1}, prefer="return=representation")
print("write ok", bool(ok), "stale write blocked", stale == [])
assert ok and stale == []
print("members", A.room_members(rid))
# outsider can't read the room
C = g["Cloud"](dummy); C._save = lambda: None
C.sign_up("legendci.%sc@gmail.com" % tag, "Ci-pass-%s3" % tag, "ci_%sc" % tag)
leak = C._http("GET", "/rest/v1/room_files?room_id=eq.%s&select=content" % rid)
print("outsider sees", leak); assert leak == []
try:
    C.invite(rid, C.uid); print("SELF-INVITE ALLOWED (bad)"); sys.exit(1)
except g["CloudError"] as e:
    print("outsider invite blocked:", str(e)[:60])
# sync
os.makedirs(g["CLOUD_DIR"], exist_ok=True)
open(os.path.join(g["CLOUD_DIR"], "hello.py"), "w").write("print('synced')\n")
print("pushed", A.push({"cfg": {"theme": "Midnight"}, "academy": {}}))
os.remove(os.path.join(g["CLOUD_DIR"], "hello.py")); A.s["sent"] = {}
got = A.pull(); print("pulled", got["files"], got["data"]); assert got["files"] == 1 and got["data"]["cfg"]["theme"] == "Midnight"
A.leave_room(rid, True); assert B.rooms() == []
for fn in ("admin_users", "admin_stats"):
    try:
        A._http("POST", "/rest/v1/rpc/" + fn, {}); print("NON-ADMIN CALLED", fn, "(bad)"); sys.exit(1)
    except g["CloudError"] as e:
        print("non-admin", fn, "blocked:", str(e)[:40])
assert A._http("POST", "/rest/v1/rpc/is_admin", {}) is False
try:
    A._http("POST", "/rest/v1/announcements", {"body": "x", "created_by": A.uid}); print("NON-ADMIN ANNOUNCED (bad)"); sys.exit(1)
except g["CloudError"] as e:
    print("non-admin announcement blocked")
print("announcements readable:", isinstance(A._http("GET", "/rest/v1/announcements?select=id&limit=1"), list))
import json as _j, urllib.request as _u
req = _u.Request(g["SUPA_URL"] + "/rest/v1/crash_reports", data=_j.dumps({"build": 0, "os": "ci", "trace": "Traceback: CI test %s" % tag}).encode(),
                 method="POST", headers={"apikey": g["SUPA_KEY"], "Authorization": "Bearer " + g["SUPA_KEY"], "Content-Type": "application/json"})
_u.urlopen(req, timeout=15).close(); print("anonymous crash report accepted")
assert A._http("GET", "/rest/v1/crash_reports?select=id&limit=5") == [], "non-admin can read crash reports"
print("non-admin cannot read crash reports")
m = A._http("POST", "/rest/v1/community_messages", {"user_id": A.uid, "body": "ci hello %s" % tag}, prefer="return=representation")[0]
assert any(x["id"] == m["id"] for x in B._http("GET", "/rest/v1/community_messages?select=id&order=id.desc&limit=20")), "B can't read chat"
B._http("DELETE", "/rest/v1/community_messages?id=eq.%d" % m["id"])
assert A._http("GET", "/rest/v1/community_messages?id=eq.%d&select=id" % m["id"]), "B deleted A's message!"
A._http("DELETE", "/rest/v1/community_messages?id=eq.%d" % m["id"]); print("chat: read by all, only the author/admin can delete")
try:
    A._http("POST", "/rest/v1/community_posts", {"user_id": A.uid, "kind": "game", "title": "x", "content": "{}", "downloads": 999}); print("FAKE DOWNLOADS ALLOWED (bad)"); sys.exit(1)
except g["CloudError"]:
    print("cannot fake download counts")
pid = A._http("POST", "/rest/v1/community_posts", {"user_id": A.uid, "kind": "theme", "title": "ci theme", "content": "{}"}, prefer="return=representation")[0]["id"]
B._http("POST", "/rest/v1/rpc/post_downloaded", {"p": pid})
assert B._http("GET", "/rest/v1/community_posts?id=eq.%d&select=downloads" % pid)[0]["downloads"] == 1
A._http("DELETE", "/rest/v1/community_posts?id=eq.%d" % pid); print("posts ok")
print("CLOUD CI PASSED")
