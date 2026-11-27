"""Kindred mini: a tiny skill-swap social app.

Backend: Python standard library only (http.server + sqlite3).
Run:     python3 server.py          then open http://localhost:8000
Env:     PORT (default 8000), DB_PATH (default kindred.db)
"""
import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
import time
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

PORT = int(os.environ.get("PORT", "8000"))
DB_PATH = os.environ.get("DB_PATH", "kindred.db")
STATIC = Path(__file__).parent / "static"
MAX_BODY = 20_000
lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  area TEXT NOT NULL DEFAULT '',
  bio TEXT NOT NULL DEFAULT '',
  teach TEXT NOT NULL DEFAULT '[]',
  learn TEXT NOT NULL DEFAULT '[]',
  token_hash TEXT NOT NULL UNIQUE,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS letters (
  user_id INTEGER NOT NULL,
  week TEXT NOT NULL,
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  created_at INTEGER NOT NULL,
  PRIMARY KEY (user_id, week)
);
CREATE TABLE IF NOT EXISTS thanks (
  from_id INTEGER NOT NULL,
  to_id INTEGER NOT NULL,
  week TEXT NOT NULL,
  PRIMARY KEY (from_id, to_id, week)
);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  host_id INTEGER NOT NULL,
  title TEXT NOT NULL,
  day TEXT NOT NULL,
  time TEXT NOT NULL DEFAULT '',
  place TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS rsvps (
  event_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL,
  PRIMARY KEY (event_id, user_id)
);
"""


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def week_key(d=None):
    y, w, _ = (d or date.today()).isocalendar()
    return f"{y}-W{w:02d}"


def h(token):
    return hashlib.sha256(token.encode()).hexdigest()


def clean(s, n):
    return str(s or "").strip()[:n]


def clean_list(v):
    if not isinstance(v, list):
        return []
    out = []
    for x in v[:20]:
        x = clean(x, 40)
        if x and x.lower() not in [o.lower() for o in out]:
            out.append(x)
    return out


def public_user(r):
    return {"id": r["id"], "name": r["name"], "area": r["area"], "bio": r["bio"],
            "teach": json.loads(r["teach"]), "learn": json.loads(r["learn"])}


class ApiError(Exception):
    def __init__(self, status, msg):
        self.status, self.msg = status, msg


class Handler(BaseHTTPRequestHandler):
    server_version = "KindredMini/0.1"

    # ---------- plumbing ----------
    def send_json(self, status, data):
        body = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            raise ApiError(413, "Too much text.")
        if not n:
            return {}
        try:
            data = json.loads(self.rfile.read(n))
        except ValueError:
            raise ApiError(400, "Bad JSON.")
        if not isinstance(data, dict):
            raise ApiError(400, "Expected an object.")
        return data

    def auth(self, conn):
        m = re.match(r"Bearer (\S+)", self.headers.get("Authorization", ""))
        if not m:
            raise ApiError(401, "Please join first.")
        r = conn.execute("SELECT * FROM users WHERE token_hash=?", (h(m.group(1)),)).fetchone()
        if not r:
            raise ApiError(401, "Your session expired. Join again.")
        return r

    def log_message(self, fmt, *args):
        pass  # keep the console quiet

    # ---------- routing ----------
    def do_GET(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def do_DELETE(self):
        self.route("DELETE")

    def route(self, method):
        path = self.path.split("?")[0]
        if not path.startswith("/api/"):
            return self.static(path) if method == "GET" else self.send_json(405, {"error": "Not allowed."})
        try:
            with lock:
                conn = db()
                try:
                    result = self.api(method, path, conn)
                    conn.commit()
                finally:
                    conn.close()
            self.send_json(200, result)
        except ApiError as e:
            self.send_json(e.status, {"error": e.msg})
        except Exception as e:  # noqa: BLE001
            print("error:", repr(e))
            self.send_json(500, {"error": "Something went wrong."})

    def static(self, path):
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        f = (STATIC / name).resolve()
        if STATIC.resolve() not in f.parents or not f.is_file():
            f = STATIC / "index.html"
        types = {".html": "text/html; charset=utf-8", ".json": "application/manifest+json",
                 ".svg": "image/svg+xml", ".js": "text/javascript", ".png": "image/png"}
        body = f.read_bytes()
        ctype = "application/json" if f.name == "assetlinks.json" else types.get(f.suffix, "application/octet-stream")
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def api(self, method, path, conn):
        W = week_key()
        now = int(time.time())

        # Join: create an account, get a token back
        if method == "POST" and path == "/api/join":
            d = self.read_json()
            name = clean(d.get("name"), 40)
            teach, learn = clean_list(d.get("teach")), clean_list(d.get("learn"))
            if not name:
                raise ApiError(400, "Add your name.")
            if not teach or not learn:
                raise ApiError(400, "Pick at least one thing to teach and one to learn.")
            token = secrets.token_urlsafe(24)
            cur = conn.execute(
                "INSERT INTO users (name, area, bio, teach, learn, token_hash, created_at) VALUES (?,?,?,?,?,?,?)",
                (name, clean(d.get("area"), 60), clean(d.get("bio"), 140), json.dumps(teach), json.dumps(learn), h(token), now))
            r = conn.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
            return {"token": token, "me": public_user(r)}

        me = self.auth(conn)
        uid = me["id"]

        if path == "/api/me":
            if method == "GET":
                return {"me": public_user(me), "week": W}
            if method == "PUT":
                d = self.read_json()
                teach, learn = clean_list(d.get("teach")), clean_list(d.get("learn"))
                if not teach or not learn:
                    raise ApiError(400, "Pick at least one thing to teach and one to learn.")
                conn.execute("UPDATE users SET name=?, area=?, bio=?, teach=?, learn=? WHERE id=?",
                             (clean(d.get("name"), 40) or me["name"], clean(d.get("area"), 60), clean(d.get("bio"), 140),
                              json.dumps(teach), json.dumps(learn), uid))
                return {"me": public_user(conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone())}

        if path == "/api/letters":
            if method == "GET":
                rows = conn.execute(
                    "SELECT l.*, u.name FROM letters l JOIN users u ON u.id=l.user_id WHERE l.week=? ORDER BY l.created_at DESC", (W,)).fetchall()
                thanked = {r["to_id"] for r in conn.execute("SELECT to_id FROM thanks WHERE from_id=? AND week=?", (uid, W))}
                got = conn.execute("SELECT COUNT(*) FROM thanks WHERE to_id=? AND week=?", (uid, W)).fetchone()[0]
                return {"week": W, "thanks_received": got, "letters": [
                    {"user_id": r["user_id"], "name": r["name"], "title": r["title"], "body": r["body"],
                     "mine": r["user_id"] == uid, "thanked": r["user_id"] in thanked} for r in rows]}
            if method == "POST":
                d = self.read_json()
                title, body = clean(d.get("title"), 90), clean(d.get("body"), 2000)
                if not title or not body:
                    raise ApiError(400, "Add a title and a few lines.")
                conn.execute("INSERT INTO letters (user_id, week, title, body, created_at) VALUES (?,?,?,?,?) "
                             "ON CONFLICT(user_id, week) DO UPDATE SET title=excluded.title, body=excluded.body",
                             (uid, W, title, body, now))
                return {"ok": True}

        m = re.fullmatch(r"/api/letters/(\d+)/thanks", path)
        if m and method == "POST":
            to = int(m.group(1))
            if to == uid:
                raise ApiError(400, "That's your own letter.")
            exists = conn.execute("SELECT 1 FROM thanks WHERE from_id=? AND to_id=? AND week=?", (uid, to, W)).fetchone()
            if exists:
                conn.execute("DELETE FROM thanks WHERE from_id=? AND to_id=? AND week=?", (uid, to, W))
            else:
                conn.execute("INSERT INTO thanks VALUES (?,?,?)", (uid, to, W))
            return {"thanked": not exists}

        if path == "/api/matches" and method == "GET":
            mt = {x.lower() for x in json.loads(me["teach"])}
            ml = {x.lower() for x in json.loads(me["learn"])}
            out = []
            for r in conn.execute("SELECT * FROM users WHERE id != ?", (uid,)):
                u = public_user(r)
                give = [x for x in u["learn"] if x.lower() in mt]
                get = [x for x in u["teach"] if x.lower() in ml]
                if give or get:
                    out.append({**u, "you_teach": give, "they_teach": get, "two_way": bool(give and get)})
            out.sort(key=lambda x: (not x["two_way"], -(len(x["you_teach"]) + len(x["they_teach"]))))
            return {"matches": out}

        if path == "/api/events":
            if method == "GET":
                rows = conn.execute(
                    "SELECT e.*, u.name AS host_name, "
                    "(SELECT COUNT(*) FROM rsvps r WHERE r.event_id=e.id) AS going, "
                    "EXISTS(SELECT 1 FROM rsvps r WHERE r.event_id=e.id AND r.user_id=?) AS me_going "
                    "FROM events e JOIN users u ON u.id=e.host_id WHERE e.day >= ? ORDER BY e.day, e.time",
                    (uid, date.today().isoformat())).fetchall()
                return {"events": [{"id": r["id"], "title": r["title"], "day": r["day"], "time": r["time"],
                                    "place": r["place"], "host": r["host_name"], "mine": r["host_id"] == uid,
                                    "going": r["going"], "me_going": bool(r["me_going"])} for r in rows]}
            if method == "POST":
                d = self.read_json()
                title, day, place = clean(d.get("title"), 80), clean(d.get("day"), 10), clean(d.get("place"), 80)
                if not title or not place or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", day):
                    raise ApiError(400, "Add what, when and where.")
                if day < date.today().isoformat():
                    raise ApiError(400, "Pick a date from today on.")
                tm = clean(d.get("time"), 5)
                conn.execute("INSERT INTO events (host_id, title, day, time, place, created_at) VALUES (?,?,?,?,?,?)",
                             (uid, title, day, tm if re.fullmatch(r"\d{2}:\d{2}", tm) else "", place, now))
                return {"ok": True}

        m = re.fullmatch(r"/api/events/(\d+)(/rsvp)?", path)
        if m:
            eid = int(m.group(1))
            ev = conn.execute("SELECT * FROM events WHERE id=?", (eid,)).fetchone()
            if not ev:
                raise ApiError(404, "That meetup is gone.")
            if m.group(2) and method == "POST":
                if conn.execute("SELECT 1 FROM rsvps WHERE event_id=? AND user_id=?", (eid, uid)).fetchone():
                    conn.execute("DELETE FROM rsvps WHERE event_id=? AND user_id=?", (eid, uid))
                    return {"going": False}
                conn.execute("INSERT INTO rsvps VALUES (?,?)", (eid, uid))
                return {"going": True}
            if not m.group(2) and method == "DELETE":
                if ev["host_id"] != uid:
                    raise ApiError(403, "Only the host can cancel this.")
                conn.execute("DELETE FROM rsvps WHERE event_id=?", (eid,))
                conn.execute("DELETE FROM events WHERE id=?", (eid,))
                return {"ok": True}

        raise ApiError(404, "Not found.")


def main():
    with db() as conn:
        conn.executescript(SCHEMA)
    print(f"Kindred mini running on http://localhost:{PORT}")
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()


if __name__ == "__main__":
    main()
