"""Part 5A: users, roles, permissions, login and a tamper-evident activity log (no GUI here, stdlib only).

Everything lives in <workspace>/accounts.db (separate from library.db, so a library rebuild never touches accounts).
  * Passwords: PBKDF2-HMAC-SHA256 + random salt, constant-time compare, re-hashed when the cost is raised.
  * Roles: viewer < editor < admin.  Per-user extras: `grant` / `deny` single permissions on top of the role.
  * Login: 5 wrong passwords lock the account for 5 minutes (also for unknown names, so nothing leaks), idle timeout.
  * Safety: the last active admin can never be deleted / disabled / demoted; a disabled user loses open sessions at once.
  * Activity log: every login, search, export, user change and refused action; each row is chained to the previous one by a
    SHA-256 hash, so `verify_log()` finds edited or deleted rows.  Purging old rows keeps an anchor so the chain still verifies.
Thread-safe.  `clock` can be replaced in tests.
"""
import os, re, csv, json, time, hmac, shutil, sqlite3, hashlib, secrets, threading, unicodedata
from dataclasses import dataclass

ITERATIONS = 200_000

PERMS = {                      # name -> (English label, Arabic label)
    "search": ("Search", "البحث"),
    "read_docs": ("Read documents", "قراءة المستندات"),
    "export": ("Export results", "تصدير النتائج"),
    "benchmark": ("Run the benchmark", "تشغيل الاختبار المرجعي"),
    "manage_docs": ("Open folders / sync library", "إدارة المجلدات والمكتبة"),
    "view_activity": ("View activity log", "عرض سجل النشاط"),
    "manage_users": ("Manage users", "إدارة المستخدمين"),
}
ROLES = {
    "viewer": {"search", "read_docs"},
    "editor": {"search", "read_docs", "export", "benchmark", "manage_docs"},
    "admin": set(PERMS),
}
SETTINGS = {"log_searches": (bool, True), "idle_minutes": (int, 30), "max_attempts": (int, 5), "lock_minutes": (int, 5)}
_COMMON = {"password", "12345678", "123456789", "qwertyui", "11111111", "iloveyou", "00000000", "password1", "abc12345"}
_USER_RE = re.compile(r"^[\w.\-]{3,32}$")


class AuthError(Exception):
    def __init__(self, code, message, **info): super().__init__(message); self.code, self.info = code, info


class PermissionDenied(AuthError):
    def __init__(self, perm): super().__init__("denied", f"Permission needed: {perm}", perm=perm)


@dataclass(eq=False)
class Handle:                 # what login() returns; pass it to every call
    token: str
    user_id: int
    username: str
    must_change: bool = False


SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS users (id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT UNIQUE NOT NULL, username TEXT NOT NULL,
    display TEXT DEFAULT '', pw TEXT NOT NULL, role TEXT NOT NULL, grants TEXT DEFAULT '[]', denies TEXT DEFAULT '[]',
    active INTEGER DEFAULT 1, must_change INTEGER DEFAULT 0, created REAL, last_login REAL DEFAULT 0,
    failed INTEGER DEFAULT 0, locked_until REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS activity (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, user_id INTEGER, username TEXT, action TEXT,
    target TEXT DEFAULT '', detail TEXT DEFAULT '', ok INTEGER DEFAULT 1, prev TEXT, hash TEXT);
CREATE INDEX IF NOT EXISTS act_ts ON activity(ts);
CREATE INDEX IF NOT EXISTS act_user ON activity(user_id);
"""


def hash_password(pw, iterations=None):
    it = iterations or ITERATIONS; salt = secrets.token_bytes(16)
    return f"pbkdf2_sha256${it}${salt.hex()}${hashlib.pbkdf2_hmac('sha256', pw.encode('utf-8'), salt, it).hex()}"


def check_password(pw, stored):
    """-> (matches, needs_rehash)"""
    try:
        algo, it, salt, digest = stored.split("$"); it = int(it)
        if algo != "pbkdf2_sha256": return False, False
        calc = hashlib.pbkdf2_hmac("sha256", pw.encode("utf-8"), bytes.fromhex(salt), it)
        return hmac.compare_digest(calc, bytes.fromhex(digest)), it < ITERATIONS
    except (ValueError, TypeError): return False, False


def generate_password(n=12):
    """Readable random password (no 0/O/1/l/I) for admin resets."""
    alpha = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    while True:
        p = "".join(secrets.choice(alpha) for _ in range(n))
        if any(c.isdigit() for c in p) and any(c.islower() for c in p) and any(c.isupper() for c in p): return p


_DUMMY = {}


def _dummy_hash():
    """Hash with the current cost, used so a wrong username costs the same time as a wrong password."""
    if _DUMMY.get("it") != ITERATIONS: _DUMMY.update(it=ITERATIONS, h=hash_password("not-a-real-password"))
    return _DUMMY["h"]


def _key(username): return unicodedata.normalize("NFKC", username.strip()).casefold()


def _safe_cell(v):
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s       # stop spreadsheet formula injection


class Accounts:
    def __init__(self, workspace, clock=time.time):
        self.dir = os.path.abspath(workspace); os.makedirs(self.dir, exist_ok=True)
        self.path = os.path.join(self.dir, "accounts.db"); self.clock = clock
        self._lock = threading.RLock(); self._sessions = {}; self._ghost = {}; self.recovered = False
        self._open()

    # ------------------------------------------------------------------ database
    def _connect(self):
        c = sqlite3.connect(self.path, check_same_thread=False, timeout=30); c.row_factory = sqlite3.Row
        c.execute("PRAGMA journal_mode=WAL"); c.execute("PRAGMA synchronous=NORMAL"); return c

    def _open(self):
        try:
            self.db = self._connect()
            if self.db.execute("PRAGMA quick_check").fetchone()[0] != "ok": raise sqlite3.DatabaseError("quick_check failed")
            self.db.executescript(SCHEMA)
        except sqlite3.DatabaseError as e:
            try: self.db.close()
            except Exception: pass
            if os.path.exists(self.path):
                shutil.move(self.path, f"{self.path}.corrupt-{int(self.clock())}")
                for ext in ("-wal", "-shm"):
                    try: os.remove(self.path + ext)
                    except OSError: pass
            self.db = self._connect(); self.db.executescript(SCHEMA); self.recovered = True
            self._log(None, "system", "database", f"accounts.db was damaged ({e}); set aside. Setup is needed again.", 0)
        self.db.commit()

    def _q(self, sql, args=()):
        with self._lock: return self.db.execute(sql, args).fetchall()

    def _x(self, sql, args=()):
        with self._lock:
            cur = self.db.execute(sql, args); self.db.commit(); return cur

    def close(self):
        with self._lock:
            try: self.db.commit(); self.db.close()
            except Exception: pass

    # ------------------------------------------------------------------ settings
    def setting(self, name):
        typ, default = SETTINGS[name]; r = self._q("SELECT v FROM meta WHERE k=?", ("s_" + name,))
        if not r: return default
        return r[0][0] == "1" if typ is bool else int(r[0][0])

    def set_setting(self, who, name, value):
        u = self._need(who, "manage_users")
        if name not in SETTINGS: raise AuthError("invalid", f"Unknown setting: {name}")
        typ, _ = SETTINGS[name]
        if typ is int:
            if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 1440: raise AuthError("invalid", f"{name} must be a whole number from 1 to 1440")
            v = str(value)
        else: v = "1" if value else "0"
        self._x("INSERT OR REPLACE INTO meta VALUES (?,?)", ("s_" + name, v)); self._log(u, "setting", name, f"set to {value}")

    # ------------------------------------------------------------------ activity log (hash chain)
    def _row_hash(self, prev, ts, uid, uname, action, target, detail, ok):
        return hashlib.sha256("\x1f".join([prev, f"{ts:.6f}", str(uid or 0), uname, action, target, detail, str(ok)]).encode("utf-8")).hexdigest()

    def _log(self, user, action, target="", detail="", ok=1):
        """user: a users row, a Handle, a username string or None (system)."""
        uid, uname = None, "system"
        if isinstance(user, (sqlite3.Row, dict)): uid, uname = user["id"], user["username"]
        elif isinstance(user, Handle): uid, uname = user.user_id, user.username
        elif isinstance(user, str): uname = user[:64]
        with self._lock:
            ts = round(self.clock(), 6); target, detail = str(target)[:200], str(detail)[:1000]
            last = self.db.execute("SELECT hash FROM activity ORDER BY id DESC LIMIT 1").fetchone()
            prev = last[0] if last else (self.db.execute("SELECT v FROM meta WHERE k='anchor'").fetchone() or ("",))[0]
            h = self._row_hash(prev, ts, uid, uname, action, target, detail, int(ok))
            self.db.execute("INSERT INTO activity (ts,user_id,username,action,target,detail,ok,prev,hash) VALUES (?,?,?,?,?,?,?,?,?)",
                            (ts, uid, uname, action, target, detail, int(ok), prev, h)); self.db.commit()

    def record(self, who, action, target="", detail="", ok=True):
        """Called by the app for searches, exports, opened documents ...  (searches are skipped when log_searches is off)."""
        u = self._user_of(who)
        if action == "search" and not self.setting("log_searches"): return
        self._log(u, action, target, detail, ok)

    def _filters(self, user=None, action=None, ok=None, since=None, until=None, text=None):
        w, a = [], []
        if user is not None:
            if isinstance(user, int): w.append("user_id=?"); a.append(user)
            else: w.append("LOWER(username)=?"); a.append(_key(user))
        if action:
            acts = [action] if isinstance(action, str) else list(action)
            w.append("(" + " OR ".join("action=? OR action LIKE ?" for _ in acts) + ")")
            for x in acts: a += [x, x + ".%"]
        if ok is not None: w.append("ok=?"); a.append(int(bool(ok)))
        if since is not None: w.append("ts>=?"); a.append(since)
        if until is not None: w.append("ts<?"); a.append(until)
        if text:
            like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
            w.append("(target LIKE ? ESCAPE '\\' OR detail LIKE ? ESCAPE '\\' OR username LIKE ? ESCAPE '\\')"); a += [like] * 3
        return (" WHERE " + " AND ".join(w)) if w else "", a

    def activity(self, who, limit=200, offset=0, **flt):
        self._need(who, "view_activity"); where, a = self._filters(**flt)
        rows = self._q(f"SELECT id,ts,user_id,username,action,target,detail,ok FROM activity{where} ORDER BY id DESC LIMIT ? OFFSET ?", a + [max(1, min(limit, 5000)), max(0, offset)])
        return [dict(r) for r in rows]

    def activity_count(self, who, **flt):
        self._need(who, "view_activity"); where, a = self._filters(**flt)
        return self._q(f"SELECT COUNT(*) FROM activity{where}", a)[0][0]

    def summary(self, who, since=None):
        """Dashboard numbers: events, logins, failed logins, refused actions, by action and by user."""
        self._need(who, "view_activity"); where, a = self._filters(since=since); and_ = (where + " AND ") if where else " WHERE "
        one = lambda sql, x=a: self._q(sql, x)[0][0]
        return dict(events=one(f"SELECT COUNT(*) FROM activity{where}"),
                    logins=one(f"SELECT COUNT(*) FROM activity{and_}action='login' AND ok=1"),
                    failed_logins=one(f"SELECT COUNT(*) FROM activity{and_}action='login' AND ok=0"),
                    denied=one(f"SELECT COUNT(*) FROM activity{and_}action='denied'"),
                    by_action={r[0]: r[1] for r in self._q(f"SELECT action, COUNT(*) FROM activity{where} GROUP BY action ORDER BY 2 DESC", a)},
                    by_user={r[0]: r[1] for r in self._q(f"SELECT username, COUNT(*) FROM activity{where} GROUP BY username ORDER BY 2 DESC LIMIT 20", a)})

    def export_activity(self, who, path, **flt):
        """CSV that opens correctly in Excel (UTF-8 BOM); spreadsheet formulas in logged text are neutralised."""
        u = self._need(who, "view_activity"); rows = self.activity(who, limit=5000, **flt)
        with open(path, "w", newline="", encoding="utf-8-sig") as f:
            wr = csv.writer(f); wr.writerow(["time", "user", "action", "target", "detail", "ok"])
            for r in reversed(rows): wr.writerow([time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(r["ts"])), _safe_cell(r["username"]), r["action"], _safe_cell(r["target"]), _safe_cell(r["detail"]), "yes" if r["ok"] else "no"])
        self._log(u, "export_activity", os.path.basename(path), f"{len(rows)} rows"); return len(rows)

    def verify_log(self):
        """-> (ok, first_bad_id or None, rows_checked).  Detects edited rows, deleted rows and re-ordered rows."""
        with self._lock:
            prev = (self.db.execute("SELECT v FROM meta WHERE k='anchor'").fetchone() or ("",))[0]; n = 0
            for r in self.db.execute("SELECT * FROM activity ORDER BY id"):
                n += 1
                if r["prev"] != prev or r["hash"] != self._row_hash(prev, r["ts"], r["user_id"], r["username"], r["action"], r["target"], r["detail"], r["ok"]): return False, r["id"], n
                prev = r["hash"]
        return True, None, n

    def purge_activity(self, who, older_than_days):
        u = self._need(who, "manage_users")
        if not isinstance(older_than_days, (int, float)) or older_than_days < 1: raise AuthError("invalid", "Keep at least 1 day of log")
        cut = self.clock() - older_than_days * 86400
        with self._lock:
            row = self.db.execute("SELECT hash FROM activity WHERE ts<? ORDER BY id DESC LIMIT 1", (cut,)).fetchone()
            first_kept = self.db.execute("SELECT id FROM activity WHERE ts>=? ORDER BY id LIMIT 1", (cut,)).fetchone()
            if not row: return 0
            # only a leading block can be removed (ids are in time order), the anchor is the hash just before the first kept row
            limit_id = (first_kept[0] if first_kept else self.db.execute("SELECT MAX(id)+1 FROM activity").fetchone()[0])
            a_row = self.db.execute("SELECT hash FROM activity WHERE id<? ORDER BY id DESC LIMIT 1", (limit_id,)).fetchone()
            if not a_row: return 0
            anchor = a_row[0]
            n = self.db.execute("DELETE FROM activity WHERE id<?", (limit_id,)).rowcount
            self.db.execute("INSERT OR REPLACE INTO meta VALUES ('anchor', ?)", (anchor,)); self.db.commit()
        self._log(u, "purge_activity", f"older than {older_than_days} days", f"{n} rows removed"); return n

    # ------------------------------------------------------------------ sessions / authorisation
    def _perms_of(self, row):
        if row["role"] == "admin": return set(PERMS)
        return (ROLES.get(row["role"], set()) | set(json.loads(row["grants"]))) - set(json.loads(row["denies"]))

    def _user_of(self, who):
        """The users row behind a Handle (or None for None / 'system'); raises when the session is invalid."""
        if who is None: return None
        return self._check(who, pending_ok=True)

    def _check(self, who, pending_ok=False):
        if not isinstance(who, Handle): raise AuthError("expired", "Please sign in")
        with self._lock:
            s = self._sessions.get(who.token); now = self.clock()
            if not s or s[0] != who.user_id: raise AuthError("expired", "Please sign in")
            if now - s[1] > self.setting("idle_minutes") * 60:
                self._sessions.pop(who.token, None); self._log(who, "session_expired"); raise AuthError("expired", "Session expired, please sign in again")
            r = self.db.execute("SELECT * FROM users WHERE id=?", (who.user_id,)).fetchone()
            if not r or not r["active"]: self._sessions.pop(who.token, None); raise AuthError("disabled", "This account is disabled")
            s[1] = now
            who.must_change = bool(r["must_change"])
            if r["must_change"] and not pending_ok: raise AuthError("must_change", "You must change your password first")
            return r

    def _need(self, who, perm):
        u = self._check(who)
        if perm not in self._perms_of(u):
            self._log(u, "denied", perm, "", 0); raise PermissionDenied(perm)
        return u

    def can(self, who, perm):
        """True / False, never raises and never logs (use it to grey out buttons)."""
        try: return perm in self._perms_of(self._check(who))
        except AuthError: return False

    def require(self, who, perm): self._need(who, perm)

    def session_state(self, who):
        """'ok' / 'must_change' / 'expired' / 'disabled' WITHOUT counting as activity (for a UI timer that must not keep a session alive)."""
        if not isinstance(who, Handle): return "expired"
        with self._lock:
            r = self.db.execute("SELECT active, must_change FROM users WHERE id=?", (who.user_id,)).fetchone()
            if r is not None and not r["active"]: return "disabled"          # checked first: disabling also drops the session
            s = self._sessions.get(who.token)
            if r is None or not s or s[0] != who.user_id: return "expired"
            if self.clock() - s[1] > self.setting("idle_minutes") * 60: return "expired"
            return "must_change" if r["must_change"] else "ok"

    def usernames(self, who):
        """Names for the activity-log user filter (needs view_activity, not manage_users)."""
        self._need(who, "view_activity")
        return [r[0] for r in self._q("SELECT DISTINCT username FROM activity UNION SELECT username FROM users ORDER BY 1 COLLATE NOCASE")]

    def me(self, who):
        u = self._check(who, pending_ok=True); return self._info(u)

    def _info(self, r):
        now = self.clock()
        return dict(id=r["id"], username=r["username"], display=r["display"] or r["username"], role=r["role"], active=bool(r["active"]),
                    grants=sorted(json.loads(r["grants"])), denies=sorted(json.loads(r["denies"])), perms=sorted(self._perms_of(r)),
                    must_change=bool(r["must_change"]), created=r["created"], last_login=r["last_login"] or None,
                    locked=r["locked_until"] > now, sessions=sum(1 for s in self._sessions.values() if s[0] == r["id"]))

    def _open_session(self, r):
        tok = secrets.token_urlsafe(24); self._sessions[tok] = [r["id"], self.clock()]
        return Handle(tok, r["id"], r["username"], bool(r["must_change"]))

    def _drop_sessions(self, uid, keep=None):
        for t in [t for t, s in self._sessions.items() if s[0] == uid and t != keep]: self._sessions.pop(t, None)

    # ------------------------------------------------------------------ setup / login
    def needs_setup(self): return self._q("SELECT COUNT(*) FROM users")[0][0] == 0

    def _password_ok(self, pw, username):
        if not isinstance(pw, str) or len(pw) < 8: raise AuthError("weak_password", "Password must be at least 8 characters")
        if len(pw) > 128: raise AuthError("weak_password", "Password is too long (128 characters at most)")
        if not pw.strip(): raise AuthError("weak_password", "Password cannot be only spaces")
        if _key(pw) == _key(username) or pw.lower() in _COMMON: raise AuthError("weak_password", "That password is too easy to guess")

    def _valid_username(self, username):
        if not isinstance(username, str) or not _USER_RE.match(username.strip()): raise AuthError("invalid", "Username: 3-32 letters, digits, dot, dash or underscore")
        return username.strip()

    def create_first_admin(self, username, password, display=""):
        with self._lock:
            if not self.needs_setup(): raise AuthError("invalid", "Setup was already done")
            username = self._valid_username(username); self._password_ok(password, username)
            cur = self._x("INSERT INTO users (key,username,display,pw,role,created) VALUES (?,?,?,?,?,?)", (_key(username), username, display.strip(), hash_password(password), "admin", self.clock()))
            r = self._q("SELECT * FROM users WHERE id=?", (cur.lastrowid,))[0]; self._log(r, "setup", username, "first administrator created")
            return self._open_session(r)

    def login(self, username, password):
        key = _key(username or ""); now = self.clock(); maxa, lockm = self.setting("max_attempts"), self.setting("lock_minutes")
        with self._lock:
            rows = self._q("SELECT * FROM users WHERE key=?", (key,)); r = rows[0] if rows else None
            locked_until = r["locked_until"] if r else self._ghost.get(key, [0, 0])[1]
            if locked_until > now:
                self._log(username or "", "login", "", "locked", 0); raise AuthError("locked", f"Too many wrong attempts. Try again in {int(locked_until - now) // 60 + 1} minute(s).", seconds=int(locked_until - now))
            ok, rehash = check_password(password or "", r["pw"] if r else _dummy_hash())      # same work for unknown names
            if not r or not ok or not r["active"]:
                if r: fails = r["failed"] + 1
                else:
                    if len(self._ghost) > 1000: self._ghost.clear()
                    g = self._ghost.setdefault(key, [0, 0]); g[0] += 1; fails = g[0]
                lock = now + lockm * 60 if fails >= maxa else 0
                if r: self._x("UPDATE users SET failed=?, locked_until=? WHERE id=?", (0 if lock else fails, lock, r["id"]))
                else: self._ghost[key] = [0 if lock else fails, lock]
                self._log(r or (username or ""), "login", "", "disabled account" if (r and ok and not r["active"]) else "wrong username or password", 0)
                if r and ok and not r["active"]: raise AuthError("disabled", "This account is disabled")
                raise AuthError("bad_credentials", "Wrong username or password")
            if rehash: self._x("UPDATE users SET pw=? WHERE id=?", (hash_password(password), r["id"]))
            self._x("UPDATE users SET failed=0, locked_until=0, last_login=? WHERE id=?", (now, r["id"]))
            r = self._q("SELECT * FROM users WHERE id=?", (r["id"],))[0]; self._log(r, "login"); return self._open_session(r)

    def logout(self, who):
        with self._lock:
            if isinstance(who, Handle) and self._sessions.pop(who.token, None): self._log(who, "logout")

    # ------------------------------------------------------------------ user management
    def _admins(self): return self._q("SELECT id FROM users WHERE role='admin' AND active=1")

    def _target(self, user_id):
        r = self._q("SELECT * FROM users WHERE id=?", (user_id,))
        if not r: raise AuthError("not_found", "No such user")
        return r[0]

    def _not_last_admin(self, r):
        if r["role"] == "admin" and r["active"] and len(self._admins()) <= 1: raise AuthError("last_admin", "This is the last active administrator")

    def list_users(self, who):
        self._need(who, "manage_users"); return [self._info(r) for r in self._q("SELECT * FROM users ORDER BY key")]

    def create_user(self, who, username, password, role="viewer", display="", must_change=True):
        a = self._need(who, "manage_users"); username = self._valid_username(username)
        if role not in ROLES: raise AuthError("invalid", f"Unknown role: {role}")
        self._password_ok(password, username)
        with self._lock:
            if self._q("SELECT 1 FROM users WHERE key=?", (_key(username),)): raise AuthError("exists", "That username is taken")
            cur = self._x("INSERT INTO users (key,username,display,pw,role,must_change,created) VALUES (?,?,?,?,?,?,?)", (_key(username), username, display.strip(), hash_password(password), role, int(must_change), self.clock()))
        self._log(a, "user.create", username, f"role={role}"); return cur.lastrowid

    def set_role(self, who, user_id, role):
        a = self._need(who, "manage_users"); r = self._target(user_id)
        if role not in ROLES: raise AuthError("invalid", f"Unknown role: {role}")
        with self._lock:
            if role != "admin": self._not_last_admin(r)
            self._x("UPDATE users SET role=? WHERE id=?", (role, user_id))
        self._log(a, "user.role", r["username"], f"{r['role']} -> {role}")

    def set_permissions(self, who, user_id, grants=(), denies=()):
        a = self._need(who, "manage_users"); r = self._target(user_id); grants, denies = set(grants), set(denies)
        bad = (grants | denies) - set(PERMS)
        if bad: raise AuthError("invalid", f"Unknown permission: {', '.join(sorted(bad))}")
        if grants & denies: raise AuthError("invalid", "A permission cannot be both granted and denied")
        if r["role"] == "admin" and (grants or denies): raise AuthError("invalid", "Administrators always have every permission")
        self._x("UPDATE users SET grants=?, denies=? WHERE id=?", (json.dumps(sorted(grants)), json.dumps(sorted(denies)), user_id))
        self._log(a, "user.permissions", r["username"], f"grant={sorted(grants)} deny={sorted(denies)}")

    def set_active(self, who, user_id, active):
        a = self._need(who, "manage_users"); r = self._target(user_id)
        with self._lock:
            if not active: self._not_last_admin(r)
            self._x("UPDATE users SET active=?, failed=0, locked_until=0 WHERE id=?", (int(bool(active)), user_id))
            if not active: self._drop_sessions(user_id)
        self._log(a, "user.enable" if active else "user.disable", r["username"])

    def set_display(self, who, user_id, display):
        a = self._need(who, "manage_users"); r = self._target(user_id); self._x("UPDATE users SET display=? WHERE id=?", (display.strip()[:64], user_id)); self._log(a, "user.rename", r["username"], display.strip()[:64])

    def unlock(self, who, user_id):
        a = self._need(who, "manage_users"); r = self._target(user_id); self._x("UPDATE users SET failed=0, locked_until=0 WHERE id=?", (user_id,)); self._log(a, "user.unlock", r["username"])

    def reset_password(self, who, user_id, new_password):
        """Admin sets a temporary password; the user must change it at the next login and loses open sessions."""
        a = self._need(who, "manage_users"); r = self._target(user_id); self._password_ok(new_password, r["username"])
        with self._lock:
            self._x("UPDATE users SET pw=?, must_change=1, failed=0, locked_until=0 WHERE id=?", (hash_password(new_password), user_id)); self._drop_sessions(user_id)
        self._log(a, "user.reset_password", r["username"])

    def delete_user(self, who, user_id):
        a = self._need(who, "manage_users"); r = self._target(user_id)
        if r["id"] == a["id"]: raise AuthError("invalid", "You cannot delete your own account (disable it instead)")
        with self._lock:
            self._not_last_admin(r); self._drop_sessions(user_id); self._x("DELETE FROM users WHERE id=?", (user_id,))
        self._log(a, "user.delete", r["username"])        # old log rows keep the name

    def kick(self, who, user_id):
        """End every open session of a user (they can sign in again)."""
        a = self._need(who, "manage_users"); r = self._target(user_id)
        with self._lock: self._drop_sessions(user_id)
        self._log(a, "user.kick", r["username"])

    def change_password(self, who, old, new):
        u = self._check(who, pending_ok=True); ok, _ = check_password(old or "", u["pw"])
        if not ok: self._log(u, "password.change", "", "wrong current password", 0); raise AuthError("bad_credentials", "Current password is wrong")
        self._password_ok(new, u["username"])
        if new == old: raise AuthError("weak_password", "Choose a different password")
        with self._lock:
            self._x("UPDATE users SET pw=?, must_change=0 WHERE id=?", (hash_password(new), u["id"])); self._drop_sessions(u["id"], keep=who.token)
        who.must_change = False; self._log(u, "password.change")


def reset_admin_offline(workspace, username, new_password):
    """Emergency recovery for someone who can open the workspace folder: sets the password of an existing user and makes
    them an active administrator.  Used by `python accounts.py reset-admin <workspace> <username>`."""
    acc = Accounts(workspace)
    try:
        rows = acc._q("SELECT * FROM users WHERE key=?", (_key(username),))
        if not rows: raise AuthError("not_found", "No such user")
        r = rows[0]; acc._password_ok(new_password, r["username"])
        acc._x("UPDATE users SET pw=?, role='admin', active=1, must_change=1, failed=0, locked_until=0 WHERE id=?", (hash_password(new_password), r["id"]))
        acc._log("offline-recovery", "user.reset_password", r["username"], "reset from the command line (admin role restored)")
    finally: acc.close()


if __name__ == "__main__":
    import sys, getpass
    if len(sys.argv) == 4 and sys.argv[1] == "reset-admin":
        pw = getpass.getpass("New password: ")
        if pw != getpass.getpass("Repeat: "): sys.exit("Passwords differ")
        try: reset_admin_offline(sys.argv[2], sys.argv[3], pw); print("Done. The user must change this password at the next sign-in.")
        except AuthError as e: sys.exit(str(e))
    else: print("Usage: python accounts.py reset-admin <workspace folder> <username>")
