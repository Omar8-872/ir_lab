"""Part 5A tests: accounts, roles, permissions, login, activity log. Run: python tests_accounts.py"""
import os, sys, csv, shutil, tempfile, sqlite3
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import accounts as A
from accounts import Accounts, AuthError, PermissionDenied

A.ITERATIONS = 1000                      # fast tests
P = F = 0
def check(name, cond, info=""):
    global P, F
    if cond: P += 1; print("PASS", name)
    else: F += 1; print("FAIL", name, info)

def raises(fn, code=None):
    try: fn()
    except AuthError as e: return code is None or e.code == code
    return False

class Clock:
    def __init__(s): s.t = 1_700_000_000.0
    def __call__(s): return s.t

T = tempfile.mkdtemp(prefix="iracc_"); clk = Clock(); acc = Accounts(T, clock=clk)

# ---- setup
check("fresh workspace needs setup", acc.needs_setup())
check("weak password refused at setup", raises(lambda: acc.create_first_admin("boss", "short"), "weak_password"))
check("bad username refused", raises(lambda: acc.create_first_admin("a b", "Strong-pass1"), "invalid"))
check("password equal to username refused", raises(lambda: acc.create_first_admin("password1", "password1"), "weak_password"))
adm = acc.create_first_admin("Boss", "Strong-pass1", "The Boss")
check("first admin created and signed in", acc.me(adm)["role"] == "admin" and not acc.needs_setup())
check("setup cannot run twice", raises(lambda: acc.create_first_admin("x2x", "Strong-pass1"), "invalid"))
_c = sqlite3.connect(os.path.join(T, "accounts.db")); raw = _c.execute("select pw from users").fetchone()[0]; _c.close()
check("password is stored hashed with salt", raw.startswith("pbkdf2_sha256$") and "Strong-pass1" not in raw)
check("same password gives different hashes", A.hash_password("abc12345x") != A.hash_password("abc12345x"))
check("check_password rejects garbage", A.check_password("x", "garbage") == (False, False))

# ---- login
check("wrong password refused", raises(lambda: acc.login("boss", "nope-nope"), "bad_credentials"))
check("unknown user gets the same error", raises(lambda: acc.login("ghost", "nope-nope"), "bad_credentials"))
h = acc.login("  BOSS ", "Strong-pass1")
check("login ignores case and spaces in the name", h.username == "Boss")
check("empty / None credentials do not crash", raises(lambda: acc.login(None, None), "bad_credentials"))

# ---- users and roles
vid = acc.create_user(adm, "viewer1", "Temp-pass-1", "viewer")
eid = acc.create_user(adm, "editor1", "Temp-pass-2", "editor", must_change=False)
check("duplicate username (any case) refused", raises(lambda: acc.create_user(adm, "VIEWER1", "Temp-pass-9"), "exists"))
check("unknown role refused", raises(lambda: acc.create_user(adm, "zed", "Temp-pass-3", "god"), "invalid"))
v = acc.login("viewer1", "Temp-pass-1")
check("new user must change password first", v.must_change and raises(lambda: acc.require(v, "search"), "must_change"))
check("must-change user can still read own info", acc.me(v)["must_change"])
check("wrong old password refused", raises(lambda: acc.change_password(v, "bad", "New-pass-77"), "bad_credentials"))
check("same new password refused", raises(lambda: acc.change_password(v, "Temp-pass-1", "Temp-pass-1"), "weak_password"))
acc.change_password(v, "Temp-pass-1", "New-pass-77")
check("password change clears the flag", not v.must_change and acc.can(v, "search"))
check("old password no longer works", raises(lambda: acc.login("viewer1", "Temp-pass-1"), "bad_credentials"))
e = acc.login("editor1", "Temp-pass-2")
check("viewer can search, cannot export", acc.can(v, "search") and not acc.can(v, "export"))
check("editor can export and manage docs, not users", acc.can(e, "export") and acc.can(e, "manage_docs") and not acc.can(e, "manage_users"))
check("admin has every permission", all(acc.can(adm, p) for p in A.PERMS))
check("non-admin cannot list users", raises(lambda: acc.list_users(v), "denied"))
check("PermissionDenied carries the permission", raises(lambda: acc.create_user(v, "hax0r", "Temp-pass-4"), "denied"))
check("refused action is logged as denied", any(r["action"] == "denied" and r["username"] == "viewer1" for r in acc.activity(adm)))
check("list_users shows everyone", [u["username"] for u in acc.list_users(adm)] == ["Boss", "editor1", "viewer1"])

# ---- per-user grants / denies
acc.set_permissions(adm, vid, grants=["export", "view_activity"])
check("grant adds a permission at once", acc.can(v, "export") and acc.can(v, "view_activity") and not acc.can(v, "manage_users"))
acc.set_permissions(adm, eid, denies=["manage_docs"])
check("deny removes a role permission", not acc.can(e, "manage_docs") and acc.can(e, "export"))
check("grant+deny of same permission refused", raises(lambda: acc.set_permissions(adm, vid, ["export"], ["export"]), "invalid"))
check("unknown permission refused", raises(lambda: acc.set_permissions(adm, vid, ["fly"]), "invalid"))
check("admins cannot be restricted", raises(lambda: acc.set_permissions(adm, adm.user_id, denies=["search"]), "invalid"))
acc.set_role(adm, eid, "viewer")
check("role change applies to open session", not acc.can(e, "export"))
check("set_role unknown user", raises(lambda: acc.set_role(adm, 9999, "viewer"), "not_found"))

# ---- last admin protection, disable, delete
check("last admin cannot be demoted", raises(lambda: acc.set_role(adm, adm.user_id, "editor"), "last_admin"))
check("last admin cannot be disabled", raises(lambda: acc.set_active(adm, adm.user_id, False), "last_admin"))
check("admin cannot delete self", raises(lambda: acc.delete_user(adm, adm.user_id), "invalid"))
acc.set_active(adm, vid, False)
check("disabling kills the open session", raises(lambda: acc.require(v, "search"), "expired") and not acc.can(v, "search"))
check("disabled user cannot log in", raises(lambda: acc.login("viewer1", "New-pass-77"), "disabled"))
acc.set_active(adm, vid, True)
check("re-enabled user can log in", acc.can(acc.login("viewer1", "New-pass-77"), "search"))
aid2 = acc.create_user(adm, "admin2", "Temp-pass-5", "admin", must_change=False)
acc.set_role(adm, aid2, "editor"); acc.set_role(adm, aid2, "admin")
acc.set_role(adm, adm.user_id, "editor")
check("with a second admin the first can step down", acc.me(adm)["role"] == "editor" and not acc.can(adm, "manage_users"))
a2 = acc.login("admin2", "Temp-pass-5")
check("second admin is now the last one", raises(lambda: acc.set_active(a2, aid2, False), "last_admin"))
acc.set_role(a2, adm.user_id, "admin")
tmp = acc.create_user(a2, "temp1", "Temp-pass-6", "viewer"); t1 = acc.login("temp1", "Temp-pass-6")
acc.delete_user(a2, tmp)
check("deleted user loses session and row", not acc.can(t1, "search") and all(u["username"] != "temp1" for u in acc.list_users(a2)))
check("deleted user stays in old log rows", any(r["username"] == "temp1" for r in acc.activity(a2, limit=500)))

# ---- reset / kick / unlock
v = acc.login("viewer1", "New-pass-77"); acc.reset_password(a2, vid, "Reset-pass-88")
check("reset ends sessions and forces change", not acc.can(v, "search") and acc.login("viewer1", "Reset-pass-88").must_change)
acc.kick(a2, vid); check("kick ends sessions", acc.me(a2)["sessions"] >= 1 and all(u["sessions"] == 0 for u in acc.list_users(a2) if u["username"] == "viewer1"))
check("generated password passes the policy", all(A.Accounts._password_ok(acc, A.generate_password(), "x") is None for _ in range(20)))

# ---- lockout
for i in range(4): raises(lambda: acc.login("editor1", "wrong-wrong"))
check("4 wrong tries do not lock yet", not next(u for u in acc.list_users(a2) if u["username"] == "editor1")["locked"])
raises(lambda: acc.login("editor1", "wrong-wrong"))
check("5th wrong try locks the account", raises(lambda: acc.login("editor1", "Temp-pass-2"), "locked"))
check("lockout shows in list_users", next(u for u in acc.list_users(a2) if u["username"] == "editor1")["locked"])
clk.t += 301
check("lock ends after 5 minutes", acc.login("editor1", "Temp-pass-2").username == "editor1")
for i in range(5): raises(lambda: acc.login("nobody", "wrong-wrong"))
check("unknown names get locked the same way", raises(lambda: acc.login("nobody", "wrong-wrong"), "locked"))
for i in range(5): raises(lambda: acc.login("viewer1", "wrong-wrong"))
acc.unlock(a2, vid); check("admin can unlock", acc.login("viewer1", "Reset-pass-88").username == "viewer1")

# ---- idle timeout + settings
s1 = acc.login("admin2", "Temp-pass-5"); clk.t += 29 * 60
check("session alive before timeout and refreshed by use", acc.can(s1, "search")); clk.t += 29 * 60
check("activity keeps the session alive", acc.can(s1, "search")); clk.t += 31 * 60
check("idle session expires", raises(lambda: acc.require(s1, "search"), "expired") and not acc.can(s1, "search"))
a2 = acc.login("admin2", "Temp-pass-5")
check("forged handle refused", raises(lambda: acc.me(A.Handle("zzz", 1, "x")), "expired") and raises(lambda: acc.me(None), "expired"))
acc.set_setting(a2, "idle_minutes", 1); clk.t += 90
check("idle_minutes setting is used", not acc.can(a2, "search"))
a2 = acc.login("admin2", "Temp-pass-5")
check("bad setting values refused", raises(lambda: acc.set_setting(a2, "idle_minutes", 0), "invalid") and raises(lambda: acc.set_setting(a2, "idle_minutes", True), "invalid") and raises(lambda: acc.set_setting(a2, "zzz", 1), "invalid"))
acc.set_setting(a2, "idle_minutes", 30)
vw = acc.login("viewer1", "Reset-pass-88"); acc.change_password(vw, "Reset-pass-88", "Final-pass-11")
check("non-admin cannot change settings", raises(lambda: acc.set_setting(vw, "log_searches", False), "denied"))

# ---- activity log
acc.set_permissions(a2, vid, grants=["view_activity"])
acc.record(vw, "search", "stemming", "q=stemming")
check("search is logged", acc.activity(a2, action="search")[0]["target"] == "stemming")
acc.set_setting(a2, "log_searches", False); acc.record(vw, "search", "secret", "")
check("log_searches off: not recorded", all(r["target"] != "secret" for r in acc.activity(a2, action="search")))
acc.set_setting(a2, "log_searches", True)
acc.record(vw, "export", "results.csv", "=HYPERLINK(\"http://x\")")
check("filter by user", all(r["username"] == "viewer1" for r in acc.activity(a2, user="VIEWER1")))
check("filter by user id", all(r["user_id"] == vid for r in acc.activity(a2, user=vid)))
check("filter by action prefix", all(r["action"].startswith("user.") for r in acc.activity(a2, action="user", limit=500)) and len(acc.activity(a2, action="user")) > 3)
check("filter failures only", all(r["ok"] == 0 for r in acc.activity(a2, ok=False)) and len(acc.activity(a2, ok=False)) > 5)
check("text filter and % is literal", len(acc.activity(a2, text="stemming")) == 1 and acc.activity(a2, text="%") == [])
check("time filter", acc.activity(a2, since=clk.t + 10) == [] and acc.activity(a2, until=1) == [])
check("paging and count agree", acc.activity_count(a2) == len(acc.activity(a2, limit=5000)) and len(acc.activity(a2, limit=3, offset=2)) == 3)
check("newest first", [r["id"] for r in acc.activity(a2, limit=10)] == sorted([r["id"] for r in acc.activity(a2, limit=10)], reverse=True))
check("viewer without permission cannot read log", raises(lambda: acc.activity(acc.login("editor1", "Temp-pass-2")), "denied"))
check("granted auditor can read log but not users", len(acc.activity(vw)) > 0 and raises(lambda: acc.list_users(vw), "denied"))
sm = acc.summary(a2)
check("summary counts", sm["logins"] > 5 and sm["failed_logins"] >= 10 and sm["denied"] >= 3 and "login" in sm["by_action"] and "viewer1" in sm["by_user"])
out = os.path.join(T, "log.csv"); n = acc.export_activity(a2, out)
rows = list(csv.reader(open(out, encoding="utf-8-sig")))
check("CSV export: header, rows, BOM", rows[0][0] == "time" and len(rows) == n + 1 and open(out, "rb").read(3) == b"\xef\xbb\xbf")
check("CSV export neutralises formulas", any(c.startswith("'=HYPERLINK") for r in rows for c in r) and not any(c.startswith("=") for r in rows for c in r))
check("export is itself logged", acc.activity(a2, action="export_activity")[0]["target"] == "log.csv")

# ---- hash chain
ok, bad, cnt = acc.verify_log(); check("log chain verifies", ok and bad is None and cnt == acc.activity_count(a2))
raw = sqlite3.connect(os.path.join(T, "accounts.db")); rid = raw.execute("select id from activity where action='export'").fetchone()[0]
raw.execute("update activity set target='innocent.csv' where id=?", (rid,)); raw.commit()
ok, bad, _ = acc.verify_log(); check("edited row detected", not ok and bad == rid)
raw.execute("update activity set target='results.csv' where id=?", (rid,)); raw.commit()
check("restoring the row heals the chain", acc.verify_log()[0])
mid = raw.execute("select id from activity where action='logout' or action='login' limit 1 offset 5").fetchone()[0]
saved = raw.execute("select * from activity where id=?", (mid,)).fetchone(); raw.execute("delete from activity where id=?", (mid,)); raw.commit()
ok, bad, _ = acc.verify_log(); check("deleted row detected", not ok and bad is not None and bad > mid)
raw.execute("insert into activity values (?,?,?,?,?,?,?,?,?,?)", saved); raw.commit(); check("re-inserting heals it", acc.verify_log()[0])
raw.close()

# ---- purge keeps the chain valid
clk.t += 40 * 86400; a2 = acc.login("admin2", "Temp-pass-5"); acc.record(a2, "search", "late", "")
before = acc.activity_count(a2)
vw = acc.login("viewer1", "Final-pass-11")
check("purge needs manage_users and 1+ day", raises(lambda: acc.purge_activity(vw, 30), "denied") and raises(lambda: acc.purge_activity(a2, 0), "invalid"))
n = acc.purge_activity(a2, 30)
check("purge removes old rows only", n > 50 and acc.activity_count(a2) < before and any(r["target"] == "late" for r in acc.activity(a2)))
check("chain still verifies after purge", acc.verify_log()[0])
acc.record(a2, "search", "after-purge", ""); check("chain keeps growing after purge", acc.verify_log()[0])
check("purge is logged", acc.activity(a2, action="purge_activity")[0]["detail"].endswith("rows removed"))
clk.t += 400 * 86400; a2 = acc.login("admin2", "Temp-pass-5"); acc.purge_activity(a2, 30); check("purge of everything keeps anchor and chain", acc.verify_log()[0])
a2 = acc.login("admin2", "Temp-pass-5"); acc.record(a2, "search", "x", ""); check("log works after full purge", acc.verify_log()[0])

# ---- persistence, corruption, offline recovery
acc.close(); acc = Accounts(T, clock=clk)
check("accounts survive restart", not acc.needs_setup() and acc.login("admin2", "Temp-pass-5").username == "admin2")
check("old sessions do not survive restart", not acc.can(a2, "search"))
acc.close(); A.reset_admin_offline(T, "editor1", "Fresh-pass-99"); acc = Accounts(T, clock=clk)
r = acc.login("editor1", "Fresh-pass-99")
check("offline reset: admin again, must change password", r.must_change and acc.me(r)["role"] == "admin")
check("offline reset is logged", acc.activity(acc.login("admin2", "Temp-pass-5"), action="user.reset_password")[0]["username"] == "offline-recovery")
check("offline reset of unknown user fails", raises(lambda: (acc.close(), A.reset_admin_offline(T, "nobody", "Fresh-pass-99")), "not_found"))
acc = Accounts(T, clock=clk); acc.close()
for ext in ("-wal", "-shm"):
    try: os.remove(os.path.join(T, "accounts.db" + ext))
    except OSError: pass
open(os.path.join(T, "accounts.db"), "wb").write(b"this is not a database" * 100)
acc = Accounts(T, clock=clk)
check("corrupt database is set aside and setup starts again", acc.recovered and acc.needs_setup() and any(f.startswith("accounts.db.corrupt-") for f in os.listdir(T)))
check("recovery is written to the new log", acc.verify_log()[0] and acc.verify_log()[2] == 1)
acc.close()

# ---- password length limits / unicode names
acc = Accounts(tempfile.mkdtemp(prefix="iracc2_"), clock=clk); h = acc.create_first_admin("مدير", "كلمة-سر-قوية1")
check("Arabic username and password work", acc.login("مدير", "كلمة-سر-قوية1").username == "مدير")
check("overlong password refused", raises(lambda: acc.create_user(h, "longpw", "x" * 129), "weak_password"))
check("password of spaces refused", raises(lambda: acc.create_user(h, "spacepw", " " * 10), "weak_password"))
acc.create_user(h, "ｍａｒｙ2", "Temp-pass-7")
check("fullwidth look-alike username is the same account", raises(lambda: acc.create_user(h, "mary2", "Temp-pass-7"), "exists"))
acc.close()

print(f"\n{P} passed, {F} failed"); shutil.rmtree(T, ignore_errors=True); sys.exit(1 if F else 0)
