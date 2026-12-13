import re
from html import escape as esc
import app as A
import serpbear, keyhelp, sitesjson, dashboard, automations, insights, theme, growth, setup, pwa, gauth
from fastapi import Form, Request
from urllib.parse import quote
from fastapi.responses import HTMLResponse, RedirectResponse

app = A.app
YT = "YouTube Data API key"
YT_FILE = "/data/youtube-api-key.txt"
SERPER = "Serper API key (for SerpBear)"
SUB = {"Automations", "Sites", "Edit site", "Keys", "Key", "Secret", "Settings", "Notes", "Edit note"}

NAV_CSS = """<style>h1,h2{overflow-wrap:anywhere}
html body nav.g{display:flex;flex-wrap:wrap;gap:6px}
html body nav.g a{display:inline-flex;align-items:center;gap:6px;flex:0 0 auto;width:auto;padding:6px 10px;font-size:12px;letter-spacing:.05em}
html body nav.g a i{font-style:normal}
html body nav.g a:last-child{margin-left:auto}
@media (max-width:700px){
 html body nav.g{display:grid;grid-template-columns:repeat(5,1fr);gap:4px;padding:6px}
 html body nav.g a{flex-direction:column;justify-content:center;gap:2px;padding:6px 2px;margin:0;min-width:0;
   font-size:9px;letter-spacing:.02em;text-align:center;line-height:1.1}
 html body nav.g a:last-child{margin-left:0}
 html body nav.g a i{font-size:19px;line-height:1.2}
 html body nav.g a span{max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
}
</style>"""


def new_page(title, body):
    back = "<p><a href=/settings>&larr; Settings</a></p>" if title in SUB else ""
    nav = "<nav class=g><a href=/><i>&#127968;</i><span>Dashboard</span></a><a href=/ideas><i>&#128161;</i><span>Ideas</span></a><a href=/pipeline><i>&#128203;</i><span>Pipeline</span></a><a href=/trends><i>&#128200;</i><span>Trends</span></a><a href=/channels><i>&#128250;</i><span>Channels</span></a><a href=/growth><i>&#128640;</i><span>Growth</span></a><a href=/site-health><i>&#129658;</i><span>Health</span></a><a href=/automations><i>&#9201;&#65039;</i><span>Jobs</span></a><a href=/business><i>&#129517;</i><span>Setup</span></a><a href=/settings><i>&#9881;&#65039;</i><span>Settings</span></a></nav>"
    return HTMLResponse(("<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>%s</title>" + pwa.HEAD + "<style>%s</style>%s%s%s<main>%s%s</main>")
                        % (esc(title), A.CSS, theme.css(A.db), NAV_CSS, nav, back, body))


def new_bare(title, body):
    return HTMLResponse(("<!doctype html><meta name=viewport content='width=device-width,initial-scale=1'><title>%s</title>" + pwa.HEAD + "<style>%s</style>%s<main>%s</main>")
                        % (esc(title), A.CSS, theme.css(A.db), body))

A.page = new_page   # every page, old and new, now uses the new top bar
A.bare = new_bare   # login and setup pages get the theme too

app.router.routes = [r for r in app.router.routes
                     if getattr(r, "path", "") != "/keys" or "GET" not in getattr(r, "methods", set())]
_keys, _settings = A.keys, A.settings
sitesjson.register(app, new_page)
pwa.register(app)
gauth.register(app, new_page, new_bare, A.db)
runs_summary = automations.register(app, new_page, A.db)
insights.register(app, new_page, A.db, sitesjson.load)
growth.register(app, new_page, A.db, sitesjson.load)
setup.register(app, new_page, A.db, sitesjson.load, sitesjson.save, keyhelp.titles)
dashboard.register(app, new_page, A.db, keyhelp.titles, sitesjson.load, runs_summary)

@app.get("/keys")
def keys_with_help(request: Request):
    msg = request.query_params.get("m", "")
    with A.db() as c:
        saved = {r["name"]: r["id"] for r in c.execute("select name,id from secrets where secret_enc<>''").fetchall()}
    html = _keys().body.decode()
    note = "<div class=card style='border-left:3px solid #2a6'>%s</div>" % esc(msg) if msg else ""
    html = html.replace("<h1>Keys and logins</h1>", "<h1>Keys and logins</h1>" + note + keyhelp.catalog_html(saved)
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
        if name == SERPER:
            ok, m = serpbear.update(A.db, A.FER, {"scraper_type": "serper", "scaping_api": secret})
            return RedirectResponse("/keys?m=" + quote("Serper key saved and " + m + "." if ok else "Serper key saved, but " + m + "."), 303)
    return RedirectResponse("/keys", 303)

# /keys/quick must match before /keys/{i}
_q = [r for r in app.router.routes if getattr(r, "path", "") == "/keys/quick"]
app.router.routes = _q + [r for r in app.router.routes if r not in _q]
