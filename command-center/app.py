import os, hmac, hashlib, time, json
from urllib.parse import quote
from html import escape as e
import psycopg
from psycopg.rows import dict_row
from fastapi import FastAPI, Request, Form
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse
from itsdangerous import URLSafeTimedSerializer, BadSignature
from cryptography.fernet import Fernet

DSN = "host=postgres dbname=seo user=cc password=%s options='-c search_path=cc'" % os.environ["CC_DB_PASSWORD"]
FER = Fernet(os.environ["CC_MASTER_KEY"].encode())
SER = URLSafeTimedSerializer(os.environ["CC_SESSION_SECRET"])
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
FAILS = {}

SCHEMA = """
create table if not exists settings(key text primary key, value text not null default '');
create table if not exists sites(id serial primary key, name text not null, url text not null default '',
  seeds text not null default '', notes text not null default '', created timestamptz default now());
create table if not exists secrets(id serial primary key, name text not null, service text not null default '',
  username text not null default '', secret_enc text not null default '', notes text not null default '',
  updated timestamptz default now());
create table if not exists notes(id serial primary key, title text not null, body text not null default '',
  updated timestamptz default now());
"""
DEFAULTS = {
  "daily_run_time": "05:15", "youtube_daily_search_limit": "100",
  "youtube_key_file": "/portainer/Files/AppData/Config/seo-youtube/secrets/youtube-api-key.txt",
  "alert_email": "", "auto_run_enabled": "yes",
}

def db():
    return psycopg.connect(DSN, row_factory=dict_row, autocommit=True)

@app.on_event("startup")
def init():
    for _ in range(30):
        try:
            with db() as c:
                c.execute(SCHEMA)
                for k, v in DEFAULTS.items():
                    c.execute("insert into settings(key,value) values(%s,%s) on conflict do nothing", (k, v))
            return
        except Exception:
            time.sleep(2)

def hash_pw(pw, salt=None):
    salt = salt or os.urandom(16).hex()
    h = hashlib.scrypt(pw.encode(), salt=bytes.fromhex(salt), n=2**14, r=8, p=1).hex()
    return salt + "$" + h

def check_pw(pw, stored):
    salt, _ = stored.split("$")
    return hmac.compare_digest(hash_pw(pw, salt), stored)

def stored_pw():
    with db() as c:
        r = c.execute("select value from settings where key='_pw'").fetchone()
    return r["value"] if r else None

def authed(req):
    t = req.cookies.get("cc")
    if not t:
        return False
    try:
        SER.loads(t, max_age=60 * 60 * 24 * 30)
        return True
    except BadSignature:
        return False

CSS = """body{font-family:system-ui,sans-serif;margin:0;background:#111;color:#eee}
main{max-width:760px;margin:0 auto;padding:12px}nav{display:flex;flex-wrap:wrap;gap:6px;padding:10px;background:#1c1c1c}
nav a{color:#9cf;text-decoration:none;padding:8px 12px;background:#262626;border-radius:6px}
input,textarea,button,select{width:100%;box-sizing:border-box;padding:10px;margin:4px 0;border-radius:6px;border:1px solid #444;background:#222;color:#eee;font-size:16px}
button{background:#2a6;border:0;font-weight:600}button.d{background:#a33}button.s{background:#555}
.card{background:#1c1c1c;border-radius:8px;padding:12px;margin:10px 0}.m{color:#999;font-size:13px}
h1,h2{margin:8px 0}a{color:#9cf}pre{white-space:pre-wrap;word-break:break-all}"""

def page(title, body):
    nav = "".join('<a href="/%s">%s</a>' % (h, n) for h, n in
        [("", "Home"), ("sites", "Sites"), ("keys", "Keys"), ("settings", "Settings"), ("notes", "Notes"), ("status", "Status"), ("tools", "Tools")])
    return HTMLResponse('<!doctype html><meta name=viewport content="width=device-width,initial-scale=1">'
        '<title>%s</title><style>%s</style><nav>%s<a href="/logout">Log out</a></nav><main>%s</main>' % (e(title), CSS, nav, body))

def bare(title, body):
    return HTMLResponse('<!doctype html><meta name=viewport content="width=device-width,initial-scale=1"><title>%s</title><style>%s</style><main>%s</main>' % (e(title), CSS, body))

@app.middleware("http")
async def gate(req: Request, call_next):
    p = req.url.path
    if p in ("/login", "/setup", "/health", "/manifest.webmanifest", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png", "/sw.js", "/privacy"):
        return await call_next(req)
    if stored_pw() is None:
        return RedirectResponse("/setup", 303)
    if not authed(req):
        nxt = p + (("?" + req.url.query) if req.url.query else "")
        return RedirectResponse("/login" + (("?next=" + quote(nxt, safe="")) if p != "/" else ""), 303)
    return await call_next(req)

@app.get("/health")
def health():
    return {"ok": True}

@app.get("/setup")
def setup_form():
    if stored_pw():
        return RedirectResponse("/login", 303)
    return bare("Set password", "<h1>Set your password</h1><div class=card><form method=post><input type=password name=pw placeholder='New password (10+ characters)' required minlength=10><input type=password name=pw2 placeholder='Repeat' required><button>Save password</button></form></div>")

@app.post("/setup")
def setup_save(pw: str = Form(...), pw2: str = Form(...)):
    if stored_pw() or pw != pw2 or len(pw) < 10:
        return RedirectResponse("/setup", 303)
    with db() as c:
        c.execute("insert into settings(key,value) values('_pw',%s)", (hash_pw(pw),))
    return RedirectResponse("/login", 303)

@app.get("/login")
def login_form(bad: int = 0, next: str = ""):
    m = "<p>Wrong password or too many tries.</p>" if bad else ""
    return bare("Log in", "<h1>Command Center</h1>%s<div class=card><form method=post><input type=hidden name=next value='%s'><input type=password name=pw placeholder=Password required autofocus><button>Log in</button></form></div>" % (m, e(safe_next(next))))

def safe_next(n):
    """Only same-site paths, never another host."""
    return n if n.startswith("/") and not n.startswith("//") and "\\" not in n else ""

@app.post("/login")
def login(req: Request, pw: str = Form(...), next: str = Form("")):
    ip = req.client.host
    n, t = FAILS.get(ip, (0, 0))
    if n >= 5 and time.time() - t < 60:
        return RedirectResponse("/login?bad=1", 303)
    st = stored_pw()
    if st and check_pw(pw, st):
        FAILS.pop(ip, None)
        r = RedirectResponse(safe_next(next) or "/", 303)
        r.set_cookie("cc", SER.dumps("ok"), max_age=60 * 60 * 24 * 30, httponly=True, samesite="lax")
        return r
    FAILS[ip] = (n + 1, time.time())
    return RedirectResponse("/login?bad=1", 303)

@app.get("/logout")
def logout():
    r = RedirectResponse("/login", 303)
    r.delete_cookie("cc")
    return r

@app.get("/")
def home():
    with db() as c:
        ns = c.execute("select count(*) n from sites").fetchone()["n"]
        nk = c.execute("select count(*) n from secrets").fetchone()["n"]
        nn = c.execute("select count(*) n from notes").fetchone()["n"]
    return page("Command Center", "<h1>Command Center</h1><div class=card><a href=/sites>%d sites</a><br><a href=/keys>%d keys and logins</a><br><a href=/notes>%d notes</a><br><a href=/settings>Settings</a><br><a href=/tools>Tool links</a></div>" % (ns, nk, nn))

def form(action, fields, vals=None, btn="Save"):
    vals = vals or {}
    out = "<form method=post action='%s'>" % action
    for name, label, kind in fields:
        v = e(str(vals.get(name, "") or ""))
        if kind == "area":
            out += "<label class=m>%s</label><textarea name=%s rows=4>%s</textarea>" % (label, name, v)
        elif kind == "secret":
            out += "<label class=m>%s</label><input type=password name=%s autocomplete=off placeholder='%s'>" % (label, name, "leave blank to keep" if vals else "")
        else:
            out += "<label class=m>%s</label><input name=%s value='%s'>" % (label, name, v)
    return out + "<button>%s</button></form>" % btn

SITE_F = [("name", "Name", "t"), ("url", "Address", "t"), ("seeds", "Seed topics (one per line)", "area"), ("notes", "Notes", "area")]

@app.get("/sites")
def sites():
    with db() as c:
        rows = c.execute("select * from sites order by id").fetchall()
    b = "<h1>Sites</h1>"
    for r in rows:
        b += "<div class=card><b>%s</b><br><span class=m>%s</span><pre>%s</pre><a href=/sites/%d>Edit</a></div>" % (e(r["name"]), e(r["url"]), e(r["seeds"]), r["id"])
    b += "<div class=card><h2>Add a site</h2>%s</div><p class=m><a href=/sites.json>sites.json export</a></p>" % form("/sites/new", SITE_F, None, "Add")
    return page("Sites", b)

@app.post("/sites/new")
def site_new(name: str = Form(...), url: str = Form(""), seeds: str = Form(""), notes: str = Form("")):
    with db() as c:
        c.execute("insert into sites(name,url,seeds,notes) values(%s,%s,%s,%s)", (name, url, seeds, notes))
    return RedirectResponse("/sites", 303)

@app.get("/sites/{i}")
def site_edit(i: int):
    with db() as c:
        r = c.execute("select * from sites where id=%s", (i,)).fetchone()
    if not r:
        return RedirectResponse("/sites", 303)
    return page("Edit site", "<h1>Edit site</h1><div class=card>%s</div><form method=post action=/sites/%d/delete onsubmit=\"return confirm('Delete this site?')\"><button class=d>Delete</button></form>" % (form("/sites/%d" % i, SITE_F, r), i))

@app.post("/sites/{i}")
def site_save(i: int, name: str = Form(...), url: str = Form(""), seeds: str = Form(""), notes: str = Form("")):
    with db() as c:
        c.execute("update sites set name=%s,url=%s,seeds=%s,notes=%s where id=%s", (name, url, seeds, notes, i))
    return RedirectResponse("/sites", 303)

@app.post("/sites/{i}/delete")
def site_del(i: int):
    with db() as c:
        c.execute("delete from sites where id=%s", (i,))
    return RedirectResponse("/sites", 303)

@app.get("/sites.json")
def sites_json():
    with db() as c:
        rows = c.execute("select name,url,seeds,notes from sites order by id").fetchall()
    return JSONResponse([{"name": r["name"], "url": r["url"], "seeds": [s.strip() for s in r["seeds"].splitlines() if s.strip()], "notes": r["notes"]} for r in rows])

KEY_F = [("name", "Name", "t"), ("service", "Service", "t"), ("username", "Username or email", "t"), ("secret", "Key, token or password", "secret"), ("notes", "Notes", "area")]

@app.get("/keys")
def keys():
    with db() as c:
        rows = c.execute("select id,name,service,username,updated from secrets order by service,name").fetchall()
    b = "<h1>Keys and logins</h1><p class=m>Secrets are encrypted in the database and shown only when you tap Reveal.</p>"
    for r in rows:
        b += "<div class=card><b>%s</b> <span class=m>%s</span><br><span class=m>%s</span><br><a href=/keys/%d>Edit or reveal</a></div>" % (e(r["name"]), e(r["service"]), e(r["username"]), r["id"])
    b += "<div class=card><h2>Add</h2>%s</div>" % form("/keys/new", KEY_F, None, "Add")
    return page("Keys", b)

@app.post("/keys/new")
def key_new(name: str = Form(...), service: str = Form(""), username: str = Form(""), secret: str = Form(""), notes: str = Form("")):
    with db() as c:
        c.execute("insert into secrets(name,service,username,secret_enc,notes) values(%s,%s,%s,%s,%s)",
                  (name, service, username, FER.encrypt(secret.encode()).decode() if secret else "", notes))
    return RedirectResponse("/keys", 303)

@app.get("/keys/{i}")
def key_edit(i: int):
    with db() as c:
        r = c.execute("select * from secrets where id=%s", (i,)).fetchone()
    if not r:
        return RedirectResponse("/keys", 303)
    b = "<h1>%s</h1><div class=card>%s</div>" % (e(r["name"]), form("/keys/%d" % i, KEY_F, r))
    b += "<form method=post action=/keys/%d/reveal><button class=s>Reveal secret</button></form>" % i
    b += "<form method=post action=/keys/%d/delete onsubmit=\"return confirm('Delete this entry?')\"><button class=d>Delete</button></form>" % i
    return page("Key", b)

@app.post("/keys/{i}")
def key_save(i: int, name: str = Form(...), service: str = Form(""), username: str = Form(""), secret: str = Form(""), notes: str = Form("")):
    with db() as c:
        if secret:
            c.execute("update secrets set name=%s,service=%s,username=%s,notes=%s,secret_enc=%s,updated=now() where id=%s",
                      (name, service, username, notes, FER.encrypt(secret.encode()).decode(), i))
        else:
            c.execute("update secrets set name=%s,service=%s,username=%s,notes=%s,updated=now() where id=%s", (name, service, username, notes, i))
    return RedirectResponse("/keys", 303)

@app.post("/keys/{i}/reveal")
def key_reveal(i: int):
    with db() as c:
        r = c.execute("select name,secret_enc from secrets where id=%s", (i,)).fetchone()
    v = FER.decrypt(r["secret_enc"].encode()).decode() if r and r["secret_enc"] else "(empty)"
    return page("Secret", "<h1>%s</h1><div class=card><pre>%s</pre></div><a href=/keys/%d>Back</a>" % (e(r["name"]), e(v), i))

@app.post("/keys/{i}/delete")
def key_del(i: int):
    with db() as c:
        c.execute("delete from secrets where id=%s", (i,))
    return RedirectResponse("/keys", 303)

@app.get("/settings")
def settings():
    with db() as c:
        rows = c.execute("select key,value from settings where key not like '\\_%' order by key").fetchall()
    b = "<h1>Settings</h1>"
    for r in rows:
        b += "<div class=card><form method=post action=/settings><input type=hidden name=key value='%s'><label class=m>%s</label><input name=value value='%s'><button>Save</button></form></div>" % (e(r["key"]), e(r["key"]), e(r["value"]))
    b += "<div class=card><h2>New setting</h2><form method=post action=/settings><input name=key placeholder=name required><input name=value placeholder=value><button>Add</button></form></div>"
    return page("Settings", b)

@app.post("/settings")
def settings_save(key: str = Form(...), value: str = Form("")):
    if not key.startswith("_"):
        with db() as c:
            c.execute("insert into settings(key,value) values(%s,%s) on conflict(key) do update set value=excluded.value", (key, value))
    return RedirectResponse("/settings", 303)

@app.get("/notes")
def notes():
    with db() as c:
        rows = c.execute("select * from notes order by updated desc").fetchall()
    b = "<h1>Notes</h1>"
    for r in rows:
        b += "<div class=card><b>%s</b><pre>%s</pre><a href=/notes/%d>Edit</a></div>" % (e(r["title"]), e(r["body"]), r["id"])
    b += "<div class=card><h2>Add</h2>%s</div>" % form("/notes/new", [("title", "Title", "t"), ("body", "Note", "area")], None, "Add")
    return page("Notes", b)

@app.post("/notes/new")
def note_new(title: str = Form(...), body: str = Form("")):
    with db() as c:
        c.execute("insert into notes(title,body) values(%s,%s)", (title, body))
    return RedirectResponse("/notes", 303)

@app.get("/notes/{i}")
def note_edit(i: int):
    with db() as c:
        r = c.execute("select * from notes where id=%s", (i,)).fetchone()
    if not r:
        return RedirectResponse("/notes", 303)
    return page("Edit note", "<h1>Edit note</h1><div class=card>%s</div><form method=post action=/notes/%d/delete onsubmit=\"return confirm('Delete?')\"><button class=d>Delete</button></form>" % (form("/notes/%d" % i, [("title", "Title", "t"), ("body", "Note", "area")], r), i))

@app.post("/notes/{i}")
def note_save(i: int, title: str = Form(...), body: str = Form("")):
    with db() as c:
        c.execute("update notes set title=%s,body=%s,updated=now() where id=%s", (title, body, i))
    return RedirectResponse("/notes", 303)

@app.post("/notes/{i}/delete")
def note_del(i: int):
    with db() as c:
        c.execute("delete from notes where id=%s", (i,))
    return RedirectResponse("/notes", 303)

TOOLS = [("SearXNG", 8087), ("n8n", 5678), ("Changedetection", 5010), ("Uptime Kuma", 3011), ("Umami", 3012),
         ("SerpBear", 3013), ("Miniflux", 3014), ("Glance", 3015), ("SEOnaut", 3016), ("Crawl4AI", 11235)]

@app.get("/tools")
def tools(req: Request):
    h = "hal9000-admin.YOUR-TAILNET.ts.net"
    b = "<h1>Tool links</h1><div class=card>" + "".join('<a href="https://%s:%d">%s</a> <span class=m>:%d</span><br>' % (h, p, n, p) for n, p in TOOLS) + "</div>"
    return page("Tools", b)
