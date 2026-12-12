import re
from html import escape as esc
import app as A
import keyhelp, sitesjson, dashboard
from fastapi import Form
from fastapi.responses import HTMLResponse, RedirectResponse

app = A.app
YT = "YouTube Data API key"
YT_FILE = "/data/youtube-api-key.txt"
SUB = {"Sites", "Edit site", "Keys", "Key", "Secret", "Settings", "Notes", "Edit note"}

def new_page(title, body):
    back = "<p><a href=/settings>&larr; Settings</a></p>" if title in SUB else ""
    nav = "<nav><a href=/>&#127968; Dashboard</a><a href=/settings style='margin-left:auto'>&#9881; Settings</a></nav>"
    return HTMLResponse("<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>%s</title><style>%s</style>%s<main>%s%s</main>"
                        % (esc(title), A.CSS, nav, back, body))

A.page = new_page   # every page, old and new, now uses the new top bar

app.router.routes = [r for r in app.router.routes
                     if getattr(r, "path", "") != "/keys" or "GET" not in getattr(r, "methods", set())]
_keys, _settings = A.keys, A.settings
sitesjson.register(app, new_page)
dashboard.register(app, new_page, A.db, keyhelp.titles, sitesjson.load)

@app.get("/keys")
def keys_with_help():
    with A.db() as c:
        saved = {r["name"]: r["id"] for r in c.execute("select name,id from secrets where secret_enc<>''").fetchall()}
    html = _keys().body.decode()
    html = html.replace("<h1>Keys and logins</h1>", "<h1>Keys and logins</h1>" + keyhelp.catalog_html(saved)
                        + "<h1 style='margin-top:28px'>&#128274; Saved logins</h1>", 1)
    html = html.replace("<h2>Add</h2>", "<h2>Add a saved login</h2><p class=m>For logins like vidIQ, TubeBuddy or Semrush, "
                        "or any key not listed above. Saved logins appear in the list above this box with Edit and Reveal.</p>", 1)
    return HTMLResponse(html)

@app.get("/settings/general")
def general():
    html = _settings().body.decode()
    html = re.sub(r"<div class=card><form method=post action=/settings><input type=hidden name=key value='youtube_key_file'>.*?</form></div>", "", html, 1, re.S)
    html = html.replace("action=/settings>", "action=/settings/general>").replace("<h1>Settings</h1>", "<h1>General settings</h1>")
    return HTMLResponse(html)

@app.post("/keys/quick")
def key_quick(name: str = Form(...), secret: str = Form(...)):
    secret = secret.strip()
    if name in keyhelp.titles() and secret:
        enc = A.FER.encrypt(secret.encode()).decode()
        with A.db() as c:
            r = c.execute("select id from secrets where name=%s", (name,)).fetchone()
            if r:
                c.execute("update secrets set secret_enc=%s, updated=now() where id=%s", (enc, r["id"]))
            else:
                c.execute("insert into secrets(name,service,secret_enc) values(%s,%s,%s)", (name, name, enc))
        if name == YT:
            with open(YT_FILE, "w") as f:
                f.write(secret + "\n")
    return RedirectResponse("/keys", 303)

# /keys/quick must match before /keys/{i}
_q = [r for r in app.router.routes if getattr(r, "path", "") == "/keys/quick"]
app.router.routes = _q + [r for r in app.router.routes if r not in _q]
