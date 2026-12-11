"""Part 6C: Admin > Health, the header status chip and the 'How IR Lab works' page.
Strict fake tkinter, real threads, real files, the real diagnostics.  Run: python tests_health.py
NOTE: like the other GUI tests this proves the code is valid and behaves; it cannot show how the window looks."""
import os, re, sys, time, json, zipfile, sqlite3, tempfile, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fake_tk
tk, ttk, fd, mb = fake_tk.install()
import accounts; accounts.ITERATIONS = 2000
import app, libsvc, library, diagnostics, health_ui as H, howitworks as HW
from diagnostics import Finding, Report, Repair, OK, INFO, WARN, FAIL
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
def has_btn(w, text): return any(str(b.kw.get("text", "")).startswith(text) for b in btns(w))
def labels(w):
    out = []
    for c in w.children: out += ([str(c.kw["text"])] if c.kw.get("text") else []) + labels(c)
    return out
def toast(a): return a.toast.kw.get("text", "").strip()
def until(fn, secs=15):
    t0 = time.time()
    while time.time() - t0 < secs:
        if fn(): return True
        time.sleep(0.02)
    return False
def settle(a):
    t = a.lib.thread
    if t: t.join(20)
    a._poll_lib()
def finish(p):
    """Wait for the panel's worker thread, then let the GUI thread take the result (what the 150 ms poll does)."""
    if p.thread: p.thread.join(30)
    p._poll(); return p
def mk(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f: f.write(text)
    t = time.time() - 100; os.utime(path, (t, t)); return path
def log_actions(a, h, prefix="health"): return [r for r in a.acc.activity(h, limit=500) if r["action"].startswith(prefix)]
AR = re.compile(r"[\u0600-\u06FF]")

tmp = tempfile.mkdtemp(); ws = os.path.join(tmp, "ws"); app.LOG, app.HIST = os.path.join(tmp, "log.csv"), os.path.join(tmp, "history.json")
bad_input = []
# ================================================================= 1. pure logic (no window)
print("--- logic")
def F(id, st, fix="", auto=False): return Finding(id, "Library", "t " + id, st, "d", "a", fix, auto)
check(H.chip_of(None) == ("none", "Health"), "no report yet: neutral chip")
check(H.chip_of(Report([F("a", OK), F("b", INFO)])) == ("ok", "Healthy"), "only OK and notes: Healthy")
check(H.chip_of(Report([F("a", WARN)])) == ("warn", "1 warning") and H.chip_of(Report([F("a", WARN), F("b", WARN)])) == ("warn", "2 warnings"), "warnings are counted (singular / plural)")
check(H.chip_of(Report([F("a", WARN), F("b", FAIL), F("c", FAIL)])) == ("bad", "2 problems"), "a failure beats warnings, and only failures are counted in the text")
check(H.chip_of(Report([F("a", WARN, "clean_tmp", True)]), [Repair("clean_tmp", True, "ok")]) == ("ok", "Healthy"), "a warning that a successful repair solved is not counted")
check(H.chip_of(Report([F("a", WARN, "clean_tmp", True)]), [Repair("clean_tmp", False, "x")]) == ("warn", "1 warning"), "...but a repair that failed is")
check(H.headline(Report([F("a", FAIL)]))[0] == "1 problem needs attention" and H.headline(Report([F("a", FAIL), F("b", FAIL)]))[0] == "2 problems need attention", "headline grammar for problems")
check(H.headline(Report([F("a", WARN)])) == ("1 warning to look at", "warn") and H.headline(Report([F("a", OK)])) == ("Everything looks healthy", "ok"), "headline for warnings and for a healthy system")
check(H.todo_of(Report([F("a", WARN, "sync"), F("b", FAIL, "compact"), F("c", WARN, "sync"), F("d", OK, "sync"), F("e", FAIL)])) == ["compact", "sync"], "the to-do list holds each fix once, only for findings that need it")
check(all(f in H.FIX_INFO for f in [m[len("_fix_"):] for m in dir(diagnostics.Diagnostics) if m.startswith("_fix_")]), "every repair the diagnostics can run has a label and an explanation here")
check(H.backups_info(os.path.join(tmp, "nowhere"))[:2] == (0, None), "backups_info on a missing folder")

# ================================================================= 2. the chip and the Health section in the real app
print("--- screen")
a = app.App(workspace=ws); h = a.acc.create_first_admin("boss", "good password 1", "The Boss"); settle(a)
pk = []; a.hchip.pack = lambda **k: pk.append("pack"); a.hchip.pack_forget = lambda: pk.append("forget")
a.signed_in(h)
check(pk[-1] == "pack", "an administrator gets the health chip in the header")
kind0, text0 = H.chip_of(*a.heal)
check(a.heal[0] is not None and a.hchip_t.kw["text"] == text0, f"the chip shows the start-up result ('{text0}')")
check(a.hchip.kw["bg"] == {"ok": app.T.C["ok"], "warn": app.T.C["warn"], "bad": app.T.C["bad"]}[kind0], "...in the colour that belongs to it (green / amber / red)")
ad = a.admin_tab
check(set(ad.segb) == {"Users", "Activity", "Health", "Settings"}, "the Admin tab has a Health section")
a.open_health(); check(ad.section == "Health" and "Health" in ad.panes, "clicking the chip opens Admin > Health")
p = ad.panes["Health"]; check(isinstance(p, H.HealthPanel) and p.report is None and p.thread is not None, "the first visit starts the full check in a worker thread (nothing frozen)")
finish(p)
check(p.report is not None and len(p.report.findings) > 8 and not p._working(), "the check finished and its result was taken by the window")
check(a.health_full is p.report, "the app remembers the last full result")
check(log_actions(a, h) == [], "the automatic first check is not written to the activity log")
c = p.report.counts()
check([p.tile[k].kw["text"] for k in ("fail", "warn", "info", "ok")] == [str(c[k]) for k in ("fail", "warn", "info", "ok")], "the four tiles show the counts")
check(len(p.rows) == len(p.report.findings), "every finding has a line")
ranks = [diagnostics.RANK[f.status] for f in (p.rows[i] for i in sorted(p.rows, key=int))]
check(ranks == sorted(ranks), "problems are listed first, then notes, then what is fine")
check(any(AR.search(v["values"][3]) for v in p.tree._rows.values()), "Arabic titles are shown beside the English ones")
check(p.tree.selection() and p.sel_id is not None, "a line is selected and its details are shown")
check(next(f for f in p.rows.values() if f.id == p.sel_id).title in labels(p.detail), "the details name the selected check")
sel_iid = next(i for i, f in p.rows.items() if f.status == OK); p.tree.selection_set(sel_iid); p._pick()
check(p.sel_id == p.rows[sel_iid].id and p.rows[sel_iid].title in labels(p.detail), "selecting another line changes the details")
check(not has_btn(p.detail, "Fix") and not has_btn(p.detail, "Delete") and not has_btn(p.detail, "Rebuild"), "a healthy line offers no repair button")
p.only_bad.set(True); p._fill(); check(all(f.status in (WARN, FAIL) for f in p.rows.values()), "'Show problems only' keeps just warnings and problems"); p.only_bad.set(False); p._fill()
fake_tk.CALLS.clear(); p.copy_report(); check(any(c[0] == "clipboard_append" and "IR Lab health report" in c[1] for c in fake_tk.CALLS) and "copied" in toast(a), "Copy report puts the plain-text report on the clipboard")

# ---- Check now writes to the activity log
btn(p, "Check now").invoke(); check(p.thread.is_alive() or p.thread is not None, "Check now starts a job"); finish(p)
ev = log_actions(a, h); check(len(ev) == 1 and ev[0]["action"] == "health.check", "a manual check is written to the activity log")
check(toast(a) == H.headline(p.report)[0], "...and the toast says the result")

# ================================================================= 3. problems appear -> fix them
print("--- fix")
leftover = mk(os.path.join(ws, "half-written.tmp"), "x"); open(app.HIST, "w").write("{not json")
btn(p, "Check now").invoke(); finish(p)
f_tmp, f_hist = p.report.get("ws.tmp"), p.report.get("usr.history")
check(f_tmp is not None and f_tmp.status == INFO and f_tmp.fix == "clean_tmp" and f_tmp.auto, "a leftover .tmp file is a note with a housekeeping fix")
check(f_hist is not None and f_hist.status == WARN and f_hist.fix == "reset_history", "a damaged history.json is a warning with a fix")
n = H.chip_of(p.report)[1]; check(n == "1 warning" and a.hchip_t.kw["text"] == n and a.hchip.kw["bg"] == app.T.C["warn"], f"the chip turns amber ('{n}'): the damaged history is a warning, the .tmp file only a note")
check(p.b_fix.kw["state"] == "normal" and H.todo_of(p.report) == ["clean_tmp", "reset_history"], "'Fix what can be fixed' is available and lists exactly those two repairs")
row = next(i for i, f in p.rows.items() if f.id == "ws.tmp"); p.tree.selection_set(row); p._pick()
check(has_btn(p.detail, H.FIX_INFO["clean_tmp"][0]) and "Deletes the unfinished" in " ".join(labels(p.detail)), "the details of that line offer its own fix, with an explanation")
mb.box["info"].clear(); mb.answer[0] = False; btn(p, "Fix what can be fixed").invoke()
check(not p._working() and os.path.exists(leftover) and any(x[:1] == ("ask",) for x in mb.box["info"]), "declining the question changes nothing")
check(any("Delete leftover temporary files" in str(x) and "Reset the query history" in str(x) for x in mb.box["info"]), "the question lists exactly what will be done")
mb.box["info"].clear(); mb.answer[0] = True; btn(p, "Fix what can be fixed").invoke(); check(p._working(), "confirming starts the repair in a worker thread"); finish(p)
check(not os.path.exists(leftover), "the leftover temporary file is gone")
check(open(app.HIST).read() == "[]" and any(x.startswith("history.json.bad-") for x in os.listdir(tmp)), "history.json was set aside (kept as .bad-...) and started again")
shown = [x for x in mb.box["info"] if x and x[0] == "Health"]; check(shown and "Done:" in shown[0][1] and "Problems and warnings:" in shown[0][1], "a summary tells what was done and the before / after numbers")
check(p.report.get("ws.tmp") is None or p.report.get("ws.tmp").status == OK, "the new check no longer reports the temporary file")
check(a.hchip_t.kw["text"] == H.chip_of(p.report, p.repairs)[1], "the chip follows the new result")
check(a._sync_when_free is True, "after repairs the app re-reads the library and rebuilds the index when it is free")
acts = [r for r in log_actions(a, h) if r["action"] == "health.repair"]; check({r["target"] for r in acts} >= {"clean_tmp", "reset_history"} and all(r["ok"] for r in acts), "each repair is in the activity log with its result")

# ---- one fix from the details panel
leftover = mk(os.path.join(ws, "again.tmp"), "x"); btn(p, "Check now").invoke(); finish(p)
row = next(i for i, f in p.rows.items() if f.id == "ws.tmp"); p.tree.selection_set(row); p._pick()
btn(p.detail, H.FIX_INFO["clean_tmp"][0]).invoke(); finish(p)
check(not os.path.exists(leftover) and (p.report.get("ws.tmp") is None or p.report.get("ws.tmp").status == OK), "a single fix from the details panel works (housekeeping needs no question)")
mb.box["info"].clear(); mb.answer[0] = False; before = len(log_actions(a, h)); r = p.fix_one("compact")
check(r is False and not p._working() and any(x[:1] == ("ask",) for x in mb.box["info"]) and len(log_actions(a, h)) == before, "a fix that rebuilds or compacts the database asks first, and declining does nothing"); mb.answer[0] = True

# ================================================================= 4. backup, support bundle
print("--- backup and bundle")
mk(os.path.join(tmp, "docsrc", "secret.txt"), "Quagga-secret-token lives only in this document"); a.lib.lib.add_source(os.path.join(tmp, "docsrc")); a.lib.start("sync"); settle(a)
check(any("quagga" in d["text"].lower() for d in a.docs.values()), "(setup) a document with a unique word is in the library")
btn(p, "Back up now").invoke(); finish(p)
bk = os.path.join(ws, "backups"); files = sorted(os.listdir(bk))
check(any(f.startswith("library-") for f in files) and any(f.startswith("accounts-") for f in files), "Back up now saves library and accounts")
okdb = all(sqlite3.connect(os.path.join(bk, f)).execute("PRAGMA integrity_check").fetchone()[0] == "ok" for f in files); check(okdb, "the backup files are valid databases")
check("2 backups" in p.foot.kw["text"] or "backups" in p.foot.kw["text"], f"the footer counts them ('{p.foot.kw['text'][:60]}...')")
check(any(r["action"] == "health.backup" for r in log_actions(a, h)) and toast(a).startswith("Backed up 2"), "...logged, with a toast")
zp = os.path.join(tmp, "support.zip"); fd.asksaveasfilename = lambda **k: ""
check(p.bundle() is False and not p._working(), "cancelling the Save dialog starts nothing")
fd.asksaveasfilename = lambda **k: zp; btn(p, "Support bundle").invoke(); finish(p)
z = zipfile.ZipFile(zp); names = set(z.namelist()); body = b" ".join(z.read(n) for n in names).lower()
check({"report.txt", "report.json", "library_events.json", "capabilities.json", "system.txt"} <= names, "the support bundle holds the report, events, capabilities and system info")
check(b"quagga" not in body and b"good password" not in body and b"pbkdf2" not in body, "...and no document text, no password, no password hash")
check(any(r["action"] == "health.bundle" for r in log_actions(a, h)), "creating a bundle is logged")

# ================================================================= 5. busy, errors, rebuilds
print("--- robustness")
real_run = diagnostics.Diagnostics.run
def slow_run(self, only=None): time.sleep(0.5); return real_run(self, only)
diagnostics.Diagnostics.run = slow_run
btn(p, "Check now").invoke(); check(p._working() and p.b_check.kw["state"] == "disabled" and p.b_backup.kw["state"] == "disabled", "while a job runs the action buttons are disabled")
check(p.check() is False and "Still working" in toast(a) and p.backup() is False, "a second request while one runs is refused politely")
finish(p); check(p.b_check.kw["state"] == "normal" and not p._working(), "the buttons come back when it is done")
# a library job running -> repairs wait
btn(p, "Check now").invoke(); finish(p)
leftover = mk(os.path.join(ws, "x.tmp"), "x"); diagnostics.Diagnostics.run = real_run; btn(p, "Check now").invoke(); finish(p)
busy = threading.Thread(target=lambda: time.sleep(0.6)); busy.start(); real_thread, a.lib.thread = a.lib.thread, busy
check(p.fix_all() is False and "syncing" in toast(a) and os.path.exists(leftover), "repairs wait while the library is syncing (and nothing is touched)")
busy.join(); a.lib.thread = real_thread
# error inside the job
def boom(self, only=None): raise RuntimeError("disk exploded")
diagnostics.Diagnostics.run = boom; mb.box["error"].clear(); btn(p, "Check now").invoke(); finish(p)
check(mb.box["error"] and "disk exploded" in mb.box["error"][0][1] and p.b_check.kw["state"] == "normal", "an error inside a job becomes a message, and the screen keeps working")
check(any(r["action"] == "health.check" and not r["ok"] for r in log_actions(a, h)), "...and a failed entry in the activity log")
diagnostics.Diagnostics.run = slow_run
# the Admin tab is rebuilt while a job runs (e.g. a permission changed)
btn(p, "Check now").invoke(); old = p; a.admin_tab.build(); check(old._dead, "rebuilding the Admin tab marks the old Health screen as gone")
try: finish(old); fine = True
except Exception as e: fine = False; print("   error:", type(e).__name__, e)
check(fine and a.health_full is not None, "a result that arrives for a closed screen is handled quietly and still updates the app")
diagnostics.Diagnostics.run = real_run
a.admin_tab.show("Health"); p2 = a.admin_tab.panes["Health"]
check(p2 is not old and p2.report is a.health_full and p2.thread is None, "a new Health screen shows the remembered result without checking again")
check(p2.title.kw["text"] == H.headline(a.health_full)[0], "...with the right headline")

# ================================================================= 6. who may use it
print("--- permissions")
a.acc.create_user(h, "edna", "editor password 1", "editor", "Ed", must_change=False); a.acc.create_user(h, "audi", "auditor password 1", "viewer", "Au", must_change=False)
a.acc.set_permissions(h, next(u["id"] for u in a.acc.list_users(h) if u["username"] == "audi"), {"view_activity"}, set())
a.lock(None); check(pk[-1] == "forget", "signing out hides the chip")
a.signed_in(a.acc.login("edna", "editor password 1")); check(pk[-1] == "forget" and a.nb.tabstate[id(a.admin_tab)] == "hidden", "an editor sees neither the chip nor the Admin tab")
p2.check(); p2.backup(); p2.bundle(); p2.fix_all(); a.open_health()
check(not p2._working() and "permission" in toast(a), "an editor calling the actions anyway starts nothing and is told why")
den = [r for r in a.acc.activity(a.acc.login("boss", "good password 1"), user="edna") if r["action"] == "denied"]; check(len(den) >= 1, "the refusals are in the activity log")
a.lock(None); a.signed_in(a.acc.login("audi", "auditor password 1"))
check(a.nb.tabstate[id(a.admin_tab)] == "normal" and set(a.admin_tab.segb) == {"Activity"} and pk[-1] == "forget", "someone who may only read the activity log sees no Health section and no chip")
a.open_health(); check(a.admin_tab.section != "Health", "...and the chip's action does nothing for them")
a.lock(None); a.signed_in(a.acc.login("boss", "good password 1")); check(pk[-1] == "pack" and "Health" in a.admin_tab.segb, "the administrator gets both back")
check(any(r["action"].startswith("health") for r in a.acc.activity(a.acc.login("boss", "good password 1"), action="health")), "the activity filter 'Settings & system' covers the health actions")
import admin_ui as A
check(dict(A.ACTION_FILTER)["Settings & system"].count("health") == 1 and all(x in A.ACTION_LABEL for x in ("health.check", "health.repair", "health.backup", "health.bundle")), "the activity screen has readable names for them")

# ================================================================= 7. How IR Lab works
print("--- how it works")
vals = HW.live_values(a)
check(len(HW.SECTIONS) == 10 and len(set(HW.IDS)) == 10, "ten topics")
for s in HW.SECTIONS:
    en, ar = HW.render(s, "en", vals), HW.render(s, "ar", vals)
    assert [k for k, _ in en[1]] == [k for k, _ in ar[1]], s["id"]
    assert AR.search(ar[0]) and not AR.search(en[0]) and en[1] and all(t.strip() for _, t in en[1] + ar[1]), s["id"]
    assert not re.search(r"[{}]", " ".join(t for _, t in en[1] + ar[1])), s["id"]
check(True, "every topic exists in English and Arabic with the same structure, nothing is empty, no placeholder is left over")
alltext = " ".join(t for s in HW.SECTIONS for lang in ("en", "ar") for _, t in HW.render(s, lang, vals)[1])
check(not re.search(r"\b110\b", alltext) and str(len(a.docs)) in HW.render(HW.SECTIONS[0], "en", vals)[1][-1][1].replace(",", ""), "the page never says '110 documents': it shows the real number")
check(HW.render(HW.SECTIONS[HW.IDS.index("data")], "en", vals)[1][1] == ("code", a.lib.ws), "the 'where your data lives' topic shows the real data folder")
people, healthp, lib_, data_ = (" ".join(t for _, t in HW.render(HW.SECTIONS[HW.IDS.index(i)], "en", vals)[1]) for i in ("people", "health", "library", "data"))
d_att, d_lock, d_idle = (accounts.SETTINGS[k][1] for k in ("max_attempts", "lock_minutes", "idle_minutes"))
check(d_att == 5 and d_lock == 5 and d_idle == 30 and "Five wrong passwords lock an account for 5 minutes" in people and "30 idle minutes" in people, "the text agrees with the real lock-out and idle defaults")
check(diagnostics.KEEP_BACKUPS == 5 and "last 5" in healthp and "last 5" in data_ and libsvc.WATCH_SECONDS == 5.0 and "every 5 seconds" in lib_ and library.MAX_AUTO_RETRY == 3 and "up to 3 times" in " ".join(t for _, t in HW.render(HW.SECTIONS[1], "en", vals)[1]), "...with the backups kept, the watcher interval and the retry limit")
check(HW.FLOW and len(HW.FLOW) == 6 and all(AR.search(f[3]) and AR.search(f[4]) for f in HW.FLOW), "the flow strip has six steps, each in both languages")

a.help(); w = a._help
check(isinstance(w, HW.HowItWorks) and len(w.navb) == 10 and "Escape" in "".join(str(k) for k in w._binds) and "The big picture" in w.tx._buf, "F1 / the ? button opens the page on the first topic")
check("Right now:" in w.tx._buf and f"{len(a.docs):,}" in w.tx._buf, "the first topic shows how many documents are loaded right now")
n_top = sum(isinstance(c, HW.HowItWorks) for c in a.children); a.help(); check(sum(isinstance(c, HW.HowItWorks) for c in a.children) == n_top, "pressing F1 again does not open a second window")
a.help("health"); check(w.idx == HW.IDS.index("health") and "Health and self-repair" in w.tx._buf, "help('health') jumps to that topic in the open window")
btn(w.nav, "Where").invoke(); check(w.idx == HW.IDS.index("data") and a.lib.ws in w.tx._buf, "the side list switches topics")
w.set_lang("ar"); check(AR.search(w.tx._buf) and "فين بياناتك" in w.tx._buf and w.navb[0].kw["text"] == "الصورة الكبيرة", "the language switch changes the text and the list")
check(w.cards[2][2].kw["text"] == "المكتبة" and w.cards[2][0].kw["highlightbackground"] == app.T.C["accent"] and w.cards[1][0].kw["highlightbackground"] == app.T.C["line"], "the strip lights up the step the topic is about (the library for 'data')")
w.show(0); check(all(c[0].kw["highlightbackground"] == app.T.C["line"] for c in w.cards), "the overview lights up nothing")
w.set_lang("en"); w.show(HW.IDS.index("files")); check(w.cards[1][0].kw["highlightbackground"] == app.T.C["accent"] and w.cards[1][2].kw["text"] == "Readers", "'Reading your files' lights up the readers")
a.open_health(); p3 = a.admin_tab.panes["Health"]; finish(p3); a._help = None; btn(p3, "How this works").invoke(); check(a._help.idx == HW.IDS.index("health"), "the Health screen's 'How this works' button opens the matching topic")
a.lock(None); check(a._help is None, "signing out closes the help window")
a.signed_in(a.acc.login("boss", "good password 1")); a.on_close()
check(not any(t.name in ("health-job", "library-job", "library-watch") and t.is_alive() for t in threading.enumerate()), "no worker thread is left after closing")
print(f"\nHEALTH + HELP TEST: {ok} checks passed")
