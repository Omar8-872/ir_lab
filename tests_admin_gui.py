"""Part 5B: sign-in screen, Admin tab and permission wiring, on the strict fake tkinter.  Run: python tests_admin_gui.py
NOTE: like tests_gui_strict.py it proves the code is valid and behaves; it cannot show how the window looks."""
import os, sys, time, types, sqlite3, tempfile, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_tk
tk, ttk, fd, mb = fake_tk.install()
import accounts; accounts.ITERATIONS = 2000          # fast hashing for the test only
import app, admin_ui as A
ok = 0
def check(cond, msg):
    global ok
    assert cond, "FAIL: " + msg
    ok += 1; print("PASS", msg)

def btns(w):
    out = []
    for c in w.children:
        if "command" in c.kw: out.append(c)
        out += btns(c)
    return out
def btn(w, text): return next(b for b in btns(w) if str(b.kw.get("text", "")).startswith(text))
def labels(w):
    out = []
    for c in w.children: out += ([str(c.kw["text"])] if c.kw.get("text") else []) + labels(c)
    return out
def toast(a): return a.toast.kw.get("text", "").strip()
def last_dialog(a, cls):
    found = []
    def walk(w):
        for c in w.children:
            if isinstance(c, cls): found.append(c)
            walk(c)
    walk(a); return found[-1] if found else None

tmp = tempfile.mkdtemp(); ws = os.path.join(tmp, "ws"); app.LOG, app.HIST = os.path.join(tmp, "log.csv"), os.path.join(tmp, "history.json")
a = app.App(workspace=ws); g = a.gate

# ---------------------------------------------------------------- first run
check(g.mode == "setup" and a.handle is None and a.S2 is not None, "first start: setup screen, nobody signed in")
check(a.sres._buf == "" and a.out is None, "nothing is searched or shown before sign-in")
g.uv.set("boss"); g.pv.set("short"); g.rv.set("short"); g.submit(); check("8 characters" in g.err.kw["text"] and a.handle is None, "weak password refused on setup")
g.pv.set("good password 1"); g.rv.set("good password 2"); g.submit(); check("different" in g.err.kw["text"] and g.pv.get() == "", "mismatched passwords refused and the fields are cleared")
g.pv.set("good password 1"); check("8 or more" in g.rules.kw["text"] and g.rules.kw["fg"] != app.T.C["ok"], "live checklist is not green while the repeat is missing")
g.rv.set("good password 1"); check(g.rules.kw["fg"] == app.T.C["ok"], "live checklist turns green when every rule is met")
g.dv.set("The Boss"); g.submit()
check(a.handle is not None and a.handle.username == "boss", "setup creates the administrator and signs in")
check("The Boss" in a.uchip_t.kw["text"] and "Administrator" in a.uchip_t.kw["text"], "header chip shows the name and role")
check(toast(a).startswith("Welcome"), "welcome toast")
check(a.nb.tabstate[id(a.admin_tab)] == "normal" and a.nb.tabstate[id(a.bench_tab)] == "normal", "admin sees the Benchmark and Admin tabs")
check(set(a.admin_tab.segb) == {"Users", "Activity", "Health", "Settings"} and a.admin_tab.section == "Users", "Admin tab has Users / Activity / Health / Settings and opens on Users")
check("Your results will appear here" in a.sres._buf and a.out and a.out["res"]["bm25"], "both tabs are filled once signed in")
check(all(w.kw.get("state") == "normal" for w, _ in a._perm_w), "admin: every gated button is enabled")

# ---------------------------------------------------------------- users: create
ad = a.admin_tab
check(set(ad.utree._rows) == {str(a.handle.user_id)} and "(you)" in ad.utree._rows[str(a.handle.user_id)]["values"][0], "user list shows the admin as (you)")
check(not any(str(b.kw.get("text", "")).startswith(("Delete", "Disable")) for b in btns(ad.detail)), "no Delete / Disable buttons on your own account")
btn(ad, "New user").invoke(); d = last_dialog(a, A.NewUser)
check(d is not None and len(d.pv.get()) == 12 and d.must.get(), "New user dialog proposes a random 12-char password, must-change on")
p0 = d.pv.get(); btn(d, "New password").invoke(); check(d.pv.get() != p0, "'New password' makes another one")
fake_tk.CALLS.clear(); btn(d, "Copy").invoke(); check(("clipboard_append", d.pv.get()) in fake_tk.CALLS, "Copy puts the temporary password on the clipboard")
d.uv.set("x"); d.create(); check("3-32" in d.err.kw["text"], "bad username explained in the dialog")
d.uv.set("Boss"); d.create(); check("taken" in d.err.kw["text"], "existing name refused (case-insensitive)")
d.uv.set("sara"); d.dv.set("Sara Ali"); temp = d.pv.get(); d.create()
check(toast(a) == "User sara created" and len(ad.users) == 2, "user created, toast, list refreshed")
sara = next(u for u in ad.users if u["username"] == "sara"); check(ad.sel_uid == sara["id"] and sara["role"] == "viewer" and sara["must_change"], "new user selected, viewer, must change password")
check(ad.utree._rows[str(sara["id"])]["values"][3] == "Must change pw", "status column says the password must be changed")

# ---------------------------------------------------------------- sign out / forced change / viewer
a.lock(None, "Signed out."); check(a.handle is None and g.mode == "login" and g.uv.get() == "boss", "sign out returns to the sign-in screen with the name filled in")
check(a.sv.get() == "" and a.qv.get() == "", "typed queries are cleared on sign out")
g.uv.set("sara"); g.pv.set("wrong pass"); g.submit(); check("Wrong username or password" in g.err.kw["text"], "wrong password message")
g.uv.set("nobody"); g.pv.set("wrong pass"); g.submit(); check("Wrong username or password" in g.err.kw["text"], "unknown user gets the same message")
g._caps(types.SimpleNamespace(state=0x2)); check(g.caps.kw["text"] == "Caps Lock is on", "Caps Lock warning"); g._caps(types.SimpleNamespace(state=0)); check(g.caps.kw["text"] == "", "warning goes away")
g.uv.set(" SARA "); g.pv.set(temp); g.submit(); check(g.mode == "change" and a.handle is None, "temporary password -> must choose a new one before entering")
g.pv.set("sara-new-pass"); g.rv.set("sara-new-pas"); g.submit(); check("different" in g.err.kw["text"], "change screen: repeat must match")
g.pv.set("sara"); g.rv.set("sara"); g.submit(); check(g.err.kw["text"] and a.handle is None, "change screen: weak password refused")
g.pv.set("sara-new-pass"); g.rv.set("sara-new-pass"); g.submit(); check(a.handle and a.handle.username == "sara", "new password saved and signed in")
check("Viewer" in a.uchip_t.kw["text"] and "Sara Ali" in a.uchip_t.kw["text"], "chip shows Sara Ali · Viewer")
check(a.nb.tabstate[id(a.admin_tab)] == "hidden" and a.nb.tabstate[id(a.bench_tab)] == "hidden", "viewer: no Admin tab, no Benchmark tab")
gated = {str(w.kw.get("text")): w.kw.get("state") for w, _ in a._perm_w}
check(gated["Search"] == "normal" and gated["Open my folder…"] == "disabled" and gated["Save report…"] == "disabled", "viewer: Search on, Open folder / Save report greyed out")
check([i.get("state") for m, i0, _ in a._perm_m for i in [m.items[i0]]] == ["disabled"] * 3, "viewer: More-menu entries Open folder / Export results / Export log disabled")
a.sv.set("inverted index"); a.simple_search(log=True); check("Inverted" in a.sres._buf or "inverted" in a.sres._buf.lower(), "viewer can search")
check("Inverted" in a.sdoc._buf or a.sdoc._buf.strip(), "viewer can read documents")
fd.asksaveasfilename = lambda **k: os.path.join(tmp, "r.csv"); a.qv.set("index"); a.search(); a.export_results()
check(not os.path.exists(os.path.join(tmp, "r.csv")) and "permission" in toast(a), "Ctrl+E as viewer: nothing saved, toast explains")
a.open_folder(); a.bench(); check("permission" in toast(a), "Ctrl+O / benchmark as viewer refused")
admin_h = a.acc.login("boss", "good password 1")
rows = a.acc.activity(admin_h, user="sara")
acts = [r["action"] for r in rows]
check("search" in acts and acts.count("denied") >= 3 and "password.change" in acts, "log has Sara's search, password change and the refused actions")
check(any(r["action"] == "denied" and r["target"] == "export" for r in rows), "refused export is logged with the permission name")

# ---------------------------------------------------------------- live permission change (admin edits Sara while she is signed in)
a.acc.set_permissions(admin_h, a.handle.user_id, grants=["export"], denies=["read_docs"])
a.apply_perms(); gated = {str(w.kw.get("text")): w.kw.get("state") for w, _ in a._perm_w}
check(gated["Save report…"] == "normal", "granted Export: the button wakes up without signing in again")
a.simple_open(a._order[0]); check("not open them" in a.sdoc._buf, "denied Read documents: the reader explains instead of showing the text")
a.trees["bm25"]._rows.update({"d09": {}}); a.trees["bm25"]._sel = ("d09",); a.on_select("bm25"); check("not open them" in a.doc._buf, "same in the Advanced tab")
a.acc.set_permissions(admin_h, a.handle.user_id, denies=["search"]); a.apply_perms()
check(a.se.kw["state"] == "disabled" and a.q.kw["state"] == "disabled" and "cannot search" in a.sres._buf, "denied Search: boxes greyed out and the reason is shown")
a.acc.set_permissions(admin_h, a.handle.user_id)

# ---------------------------------------------------------------- session ends elsewhere / idle
a.acc.set_active(admin_h, a.handle.user_id, False); a._tick()
check(a.handle is None and g.mode == "login" and any("disabled" in t for t in labels(g)), "disabled by an admin: Sara is sent to sign-in with the reason")
a.acc.set_active(admin_h, sara["id"], True)
g.uv.set("sara"); g.pv.set("sara-new-pass"); g.submit(); check(a.handle and a.handle.username == "sara", "re-enabled: Sara signs in again")
a.acc.kick(admin_h, sara["id"]); a._tick(); check(a.handle is None and any("ended" in t for t in labels(g)), "'Sign out now' by an admin ends her session")
g.pv.set("sara-new-pass"); g.submit(); a.last_input = time.time() - 31 * 60; a._tick()
check(a.handle is None and any("30 minutes" in t for t in labels(g)), "30 idle minutes -> signed out with a clear message")
check(any(r["action"] == "session_expired" for r in a.acc.activity(admin_h, user="sara")), "idle sign-out is logged")
g.pv.set("sara-new-pass"); g.submit(); a.last_input = 0; a._ping = 0; a._touch(); check(a.handle and time.time() - a.last_input < 5, "a key press counts as activity")
a.acc._sessions[a.handle.token][1] -= 31 * 60; a.search(log=True)
for _ in range(20):                                  # allowed() schedules the lock with after(0); the fake does not run timers, so run it here
    if a.handle is None: break
    a._tick()
check(a.handle is None, "an expired server-side session also leads back to sign-in")

# ---------------------------------------------------------------- lockout
for i in range(5): g.uv.set("sara"); g.pv.set("bad-%d-pass" % i); g.submit()
check("locked for 5 minutes" in g.err.kw["text"], "wrong-password message warns about the lock limit")
g.pv.set("sara-new-pass"); g.submit(); check(a.handle is None and "Too many wrong attempts" in g.err.kw["text"] and "minute" in g.err.kw["text"], "after 5 misses even the right password waits (message shows minutes)")

# ---------------------------------------------------------------- admin: users panel
g.uv.set("boss"); g.pv.set("good password 1"); g.submit(); ad = a.admin_tab; ad.load_users()
check(ad.utree._rows[str(sara["id"])]["values"][3] == "Locked" and "locked" in ad.utree._rows[str(sara["id"])]["tags"], "admin sees Sara as Locked (amber row)")
ad.sel_uid = sara["id"]; ad._detail()
check(any("Locked after" in t for t in labels(ad.detail)), "detail panel explains the lock")
btn(ad.detail, "Unlock").invoke(); check(toast(a) == "Unlocked: sara" and not a.acc.list_users(a.handle)[1]["locked"], "Unlock button")
ad.drole.set("Editor"); ad._role_changed(); check(ad.pvars["export"].get() and ad.pvars["benchmark"].get() and not ad.pvars["manage_users"].get(), "choosing Editor ticks the editor defaults")
ad.pvars["benchmark"].set(False); ad.pvars["view_activity"].set(True); ad._marks()
check(ad.pmark["benchmark"].kw["text"] == "REMOVED" and ad.pmark["view_activity"].kw["text"] == "ADDED" and ad.pmark["export"].kw["text"] == "", "ADDED / REMOVED marks show differences from the role")
ad.dname.set("Sara A."); ad.save_user(); s2 = next(u for u in ad.users if u["id"] == sara["id"])
check(s2["role"] == "editor" and s2["grants"] == ["view_activity"] and s2["denies"] == ["benchmark"] and s2["display"] == "Sara A.", "Save changes stores role, grant, deny and name")
check(toast(a) == "Saved sara", "save toast")
ad.save_user(); check(toast(a) == "Nothing to save", "saving again with no change says so")
ad.drole.set("Administrator"); ad._role_changed(); check(all(v.get() for v in ad.pvars.values()) and all(c.kw["state"] == "disabled" for c in ad.pchk.values()), "Administrator: everything ticked and locked")
ad.save_user(); s2 = next(u for u in ad.users if u["id"] == sara["id"]); check(s2["role"] == "admin" and s2["grants"] == [] and s2["denies"] == [], "promote to admin clears custom grants / denies first")
ad.drole.set("Viewer"); ad._role_changed(); ad.save_user(); s2 = next(u for u in ad.users if u["id"] == sara["id"]); check(s2["role"] == "viewer", "demote back to viewer")
ad.sel_uid = a.handle.user_id; ad._detail(); ad.drole.set("Viewer"); ad._role_changed(); n_err = len(mb.box["error"]); ad.save_user()
check(len(mb.box["error"]) == n_err + 1 and "last active administrator" in mb.box["error"][-1][1], "the only admin cannot demote themselves (clear error)")
check(a.acc.me(a.handle)["role"] == "admin" and a.nb.tabstate[id(a.admin_tab)] == "normal", "...and nothing changed")
ad.sel_uid = sara["id"]; ad._detail(); btn(ad.detail, "Reset password").invoke(); sec = last_dialog(a, A.ShowSecret)
check(sec is not None and len(sec.pw.kw["text"]) == 12 and next(u for u in a.acc.list_users(a.handle) if u["id"] == sara["id"])["must_change"], "Reset password shows a one-time temporary password; must change at next sign-in")
newpw = sec.pw.kw["text"]; check(a.acc.login("sara", newpw).must_change, "the shown password really works")
mb.answer[0] = False; btn(ad.detail, "Disable").invoke(); check(next(u for u in a.acc.list_users(a.handle) if u["id"] == sara["id"])["active"], "Disable asks first; 'No' changes nothing")
mb.answer[0] = True; btn(ad.detail, "Disable").invoke(); check(not next(u for u in a.acc.list_users(a.handle) if u["id"] == sara["id"])["active"] and ad.utree._rows[str(sara["id"])]["values"][3] == "Disabled", "Disable: confirmed, status Disabled")
btn(ad.detail, "Enable").invoke(); check(next(u for u in a.acc.list_users(a.handle) if u["id"] == sara["id"])["active"], "Enable")
btn(ad, "New user").invoke(); d = last_dialog(a, A.NewUser); d.uv.set("temp.user"); d.role.set("Editor"); d._tip(); check("export" in d.rtip.kw["text"].lower(), "role hint in the New user dialog"); d.create()
tu = next(u for u in ad.users if u["username"] == "temp.user"); check(tu["role"] == "editor", "dialog creates an editor")
ad.sel_uid = tu["id"]; ad._detail(); mb.answer[0] = True; btn(ad.detail, "Delete").invoke()
check(all(u["username"] != "temp.user" for u in ad.users) and toast(a) == "Deleted temp.user", "Delete (confirmed) removes the user")

# ---------------------------------------------------------------- activity panel
ad.show("Activity"); check(ad.section == "Activity" and ad.segb["Activity"].kw["style"] == "SegOn.TButton", "segmented control switches to Activity")
check(len(ad.ltree._rows) > 10 and int(ad.tile["events"].kw["text"].replace(",", "")) >= len(ad.ltree._rows) and int(ad.tile["denied"].kw["text"]) >= 3, "log rows and summary tiles are filled")
check(int(ad.tile["failed_logins"].kw["text"]) >= 7, "failed sign-ins are counted")
check("Everyone" in ad.cb_user.kw["values"] and "sara" in ad.cb_user.kw["values"] and "nobody" in ad.cb_user.kw["values"], "user filter lists everyone seen in the log (even unknown names)")
ad.fbad.set(True); ad.reload_log(); check(ad.ltree._rows and all("bad" in r["tags"] for r in ad.ltree._rows.values()), "'Failures only' shows red rows only")
ad.fbad.set(False); ad.fuser.set("sara"); ad.fact.set("Refused actions"); ad.reload_log()
check(ad.ltree._rows and all(v["values"][1] == "sara" and v["values"][2] == "Refused" for v in ad.ltree._rows.values()), "user + action filters")
ad.fuser.set("Everyone"); ad.fact.set("All actions"); ad.ftext.set("inverted"); ad.reload_log(); check(ad.ltree._rows and all("inverted" in " ".join(map(str, v["values"])).lower() for v in ad.ltree._rows.values()), "text filter")
ad.ftext.set("zzz-nothing"); ad.reload_log(); check(ad.pinfo.kw["text"] == "Nothing matches these filters" and ad.b_old.kw["state"] == "disabled", "empty result says so")
ad.ftext.set(""); ad.reload_log(); check(ad.b_new.kw["state"] == "disabled", "first page: 'Newer' disabled")
ad.ltree._sel = (next(iter(ad.ltree._rows)),); ad._row_detail(); check(mb.box["info"][-1][0] == "Activity entry", "double-click opens the full entry")
fd.asksaveasfilename = lambda **k: os.path.join(tmp, "act.csv"); btn(ad, "Export CSV").invoke()
rows = list(csv.reader(open(os.path.join(tmp, "act.csv"), encoding="utf-8-sig"))); check(rows[0] == ["time", "user", "action", "target", "detail", "ok"] and len(rows) > 10 and "Saved" in toast(a), "Export CSV writes the filtered log")
btn(ad, "Check integrity").invoke(); check("intact" in mb.box["info"][-1][1], "integrity check: intact")
mb.answer[0] = True; btn(ad, "Delete older").invoke(); check("Deleted 0" in toast(a), "cleanup keeps recent entries (nothing older than 90 days)")
db = sqlite3.connect(os.path.join(ws, "accounts.db")); db.execute("UPDATE activity SET detail='edited' WHERE id=3"); db.commit(); db.close()
btn(ad, "Check integrity").invoke(); check("#3" in mb.box["error"][-1][1], "integrity check finds the edited entry")

# ---------------------------------------------------------------- settings
ad.show("Settings"); check(ad.s_vals["idle_minutes"].get() == "30" and ad.s_log.get() is True, "settings show the current values")
ad.s_vals["idle_minutes"].set("abc"); ad.save_settings(); check("whole numbers" in ad.s_err.kw["text"], "non-numbers refused")
ad.s_vals["idle_minutes"].set("5000"); ad.save_settings(); check("1 to 1440" in ad.s_err.kw["text"], "out of range refused")
ad.s_vals["idle_minutes"].set("10"); ad.s_log.set(False); ad.save_settings(); check(a.acc.setting("idle_minutes") == 10 and a.acc.setting("log_searches") is False and toast(a) == "Settings saved", "settings saved")
n0 = a.acc.activity_count(a.handle, action="search"); a.qv.set("ranking"); a.search(log=True); check(a.acc.activity_count(a.handle, action="search") == n0, "searches are no longer logged when switched off")
a.last_input = time.time() - 11 * 60; a._tick(); check(a.handle is None and any("10 minutes" in t for t in labels(g)), "new idle limit (10 min) is used")
g.pv.set("good password 1"); g.submit()

# ---------------------------------------------------------------- change password + user menu + close
a.user_menu(); check([i["label"] for i in a.umenu.items][-2:] == ["Change password…", "Sign out"], "user menu: Change password / Sign out")
cp = A.ChangePassword(a); cp.ov.set("nope-nope"); cp.nv.set("brand new pass"); cp.rv.set("brand new pass"); cp.save(); check("wrong" in cp.err.kw["text"], "change password: wrong current password")
cp.ov.set("good password 1"); cp.save(); check(toast(a) == "Password changed" and a.acc.login("boss", "brand new pass"), "change password works")
viewer = a.acc.create_user(a.handle, "only.logs", "temp pass 99", "viewer", must_change=False); a.acc.set_permissions(a.handle, viewer, grants=["view_activity"])
a.lock(None, "x"); g.uv.set("only.logs"); g.pv.set("temp pass 99"); g.submit()
check(a.nb.tabstate[id(a.admin_tab)] == "normal" and set(a.admin_tab.segb) == {"Activity"}, "a viewer with only 'view activity' sees an Admin tab with just Activity")
check(not any(str(b.kw.get("text", "")).startswith("Delete older") for b in btns(a.admin_tab)), "...and cannot delete old entries")
a.on_close(); db = sqlite3.connect(os.path.join(ws, "accounts.db")); last = db.execute("SELECT username, action FROM activity ORDER BY id DESC LIMIT 1").fetchone(); db.close()
check(last == ("only.logs", "logout"), "closing the window signs out (logged) and closes the database")
print(f"\nADMIN GUI TEST: {ok} checks passed")
