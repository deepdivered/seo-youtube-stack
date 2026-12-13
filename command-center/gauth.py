"""Sign in with Google once; the Command Center then reads Search Console and YouTube Analytics with Ed's own access.
Client (id + secret) and the refresh token live encrypted in cc.secrets. Nothing here prints a secret."""
import json, secrets as _sec, time, urllib.parse, urllib.request
from html import escape as e
from fastapi import Request
from fastapi.responses import HTMLResponse, RedirectResponse

CLIENT = "Google sign-in client"
TOKEN = "Google sign-in (token)"
YT_PREFIX = "YouTube sign-in: "   # + channel id; one per channel (each Brand Account needs its own sign-in)
YT_SCOPES = ["https://www.googleapis.com/auth/youtube.readonly", "https://www.googleapis.com/auth/yt-analytics.readonly"]
REDIRECT = "https://seo-center.YOUR-TAILNET.ts.net/oauth/google/callback"
SCOPES = ["openid", "email",
          "https://www.googleapis.com/auth/webmasters.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly",
          "https://www.googleapis.com/auth/youtube.readonly"]
_cache = {}


def _get(db, fer, name):
    with db() as c:
        r = c.execute("select username, secret_enc from secrets where name=%s and secret_enc<>''", (name,)).fetchone()
    if not r:
        return None, None
    return r["username"], fer.decrypt(r["secret_enc"].encode()).decode()


def _put(db, fer, name, user, secret):
    enc = fer.encrypt(secret.encode()).decode()
    with db() as c:
        r = c.execute("select id from secrets where name=%s", (name,)).fetchone()
        if r:
            c.execute("update secrets set username=%s, secret_enc=%s, updated=now() where id=%s", (user, enc, r["id"]))
        else:
            c.execute("insert into secrets(name,service,username,secret_enc) values(%s,'google',%s,%s)", (name, user, enc))


def client(db, fer):
    _, s = _get(db, fer, CLIENT)
    if not s:
        return None
    d = json.loads(s)
    return d.get("web") or d.get("installed") or d


def _post(url, data):
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(),
                                 headers={"Content-Type": "application/x-www-form-urlencoded"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def access_token(db, fer, name=TOKEN):
    """A fresh access token (1 hour) for a saved sign-in, or None if not signed in."""
    c = _cache.get(name)
    if c and c[1] > time.time() + 120:
        return c[0]
    cl = client(db, fer)
    _, rt = _get(db, fer, name)
    if not cl or not rt:
        return None
    d = _post("https://oauth2.googleapis.com/token", {"client_id": cl["client_id"], "client_secret": cl["client_secret"],
                                                      "refresh_token": rt, "grant_type": "refresh_token"})
    _cache[name] = (d["access_token"], time.time() + int(d.get("expires_in", 3600)))
    return d["access_token"]


def yt_signins(db):
    with db() as c:
        return c.execute("select name, username from secrets where name like %s and secret_enc<>'' order by username", (YT_PREFIX + "%",)).fetchall()


def yt_tokens(db, fer):
    """{channel_id: access token} for every connected channel; skips any that fail."""
    out = {}
    for r in yt_signins(db):
        try:
            out[r["name"][len(YT_PREFIX):]] = access_token(db, fer, r["name"])
        except Exception:
            pass
    return out


def gget(db, fer, url, body=None):
    t = access_token(db, fer)
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + t, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def gsc_sites(db, fer):
    return gget(db, fer, "https://www.googleapis.com/webmasters/v3/sites").get("siteEntry", [])


def match_property(site, props):
    """Search Console property for a sites.json site, best match first."""
    s = site.lower().removeprefix("www.")
    for want in ("sc-domain:" + s, "https://" + s + "/", "https://www." + s + "/", "http://" + s + "/", "http://www." + s + "/"):
        for p in props:
            if p["siteUrl"].lower() == want and p.get("permissionLevel") != "siteUnverifiedUser":
                return p["siteUrl"]
    return None


PRIVACY = """<h1>SEO Command Center: privacy</h1><div class=card>
<p>SEO Command Center is a private tool run by Ed Heiser for his own businesses and clients. It is not offered to the public.</p>
<p>When you sign in with Google, it reads (never changes) Search Console search data and YouTube channel statistics for sites and channels
you already have access to. That data is stored on Ed's own server, used only to suggest content and SEO improvements, and never sold or shared.</p>
<p>You can remove access at any time at <a href="https://myaccount.google.com/permissions">myaccount.google.com/permissions</a>,
or with Disconnect on the Command Center's Google page, which deletes the stored sign-in.</p>
<p>Questions: the support email shown on the Google sign-in screen.</p></div>"""


def register(app, page, bare, db):
    import app as A

    @app.get("/privacy")
    def privacy():
        return bare("Privacy", PRIVACY)

    @app.get("/google")
    def google_page(msg: str = ""):
        cl = client(db, A.FER)
        who, rt = _get(db, A.FER, TOKEN)
        b = "<h1>Google sign-in</h1>"
        if msg:
            b += "<div class=card>%s</div>" % e(msg)
        b += ("<div class=card>Sign in once with the Google account that can see your sites in Search Console and owns your YouTube channels. "
              "The Command Center then reads (never changes) your search data and channel stats every day.</div>")
        if not cl:
            return page("Google", b + "<div class=card>The sign-in client isn't saved yet. Ask Claude to load it.</div>")
        if rt:
            b += "<div class=card>&#9989; Signed in as <b>%s</b>" % e(who or "your Google account")
            try:
                props = gsc_sites(db, A.FER)
                b += "<h2 class=sec>Search Console sites this account sees</h2><table class=k><tr><th>Property</th><th>Access</th></tr>"
                b += "".join("<tr><td>%s</td><td>%s</td></tr>" % (e(p["siteUrl"]), e(p.get("permissionLevel", "").replace("site", ""))) for p in props)
                b += "</table>"
                if not props:
                    b += "<p class=m>None yet. Add or verify your sites in Search Console with this account.</p>"
            except Exception as ex:
                b += "<p class=m>Couldn't list Search Console sites (%s).</p>" % e(str(ex)[:80])
            b += ("<form method=post action=/google/disconnect style='margin-top:10px'><button class=s>Disconnect</button></form>"
                  "<p class=m>Signed in with the wrong account? Disconnect, then sign in again.</p></div>")
        else:
            b += "<div class=card><a class=btn href=/google/start>Sign in with Google</a><p class=m>Google may warn that the app isn't verified. It's your own app: tap Advanced, then Go to SEO Command Center.</p></div>"
        b += "<h2 class=sec>YouTube channels</h2><div class=card id=yt>"
        b += ("<p class=m>YouTube Analytics (watch time, how long people watch, where views come from, what they searched) needs one sign-in "
              "per channel. Tap Connect, pick your Google account, then pick the <b>channel</b> on the next screen. Repeat for each channel.</p>")
        for r in yt_signins(db):
            b += ("<div class=ci><div style='flex:1'>&#9989; <b>%s</b><div class='m url'>%s</div></div><form method=post action=/google/youtube/disconnect>"
                  "<input type=hidden name=name value='%s'><button class=s>Disconnect</button></form></div>") % (e(r["username"]), e(r["name"][len(YT_PREFIX):]), e(r["name"]))
        b += "<a class=btn href=/google/youtube/start>Connect a YouTube channel</a></div>"
        return page("Google", b)

    def _auth_redirect(scopes, purpose):
        cl = client(db, A.FER)
        if not cl:
            return RedirectResponse("/google", 303)
        st = purpose + "." + _sec.token_urlsafe(24)
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urllib.parse.urlencode({
            "client_id": cl["client_id"], "redirect_uri": REDIRECT, "response_type": "code", "scope": " ".join(scopes),
            "access_type": "offline", "prompt": "consent select_account", "state": st})
        r = RedirectResponse(url, 303)
        r.set_cookie("g_state", st, max_age=600, httponly=True, secure=True, samesite="lax")
        return r

    @app.get("/google/youtube/start")
    def yt_start():
        return _auth_redirect(YT_SCOPES, "yt")

    @app.post("/google/youtube/disconnect")
    async def yt_disconnect(request: Request):
        f = await request.form()
        n = f.get("name", "")
        if n.startswith(YT_PREFIX):
            _, rt = _get(db, A.FER, n)
            if rt:
                try:
                    _post("https://oauth2.googleapis.com/revoke", {"token": rt})
                except Exception:
                    pass
            with db() as c:
                c.execute("delete from secrets where name=%s", (n,))
            _cache.pop(n, None)
        return RedirectResponse("/google?msg=" + urllib.parse.quote("Channel disconnected.") + "#yt", 303)

    @app.get("/google/start")
    def start():
        return _auth_redirect(SCOPES, "gsc")

    @app.get("/oauth/google/callback")
    def callback(request: Request, code: str = "", state: str = "", error: str = ""):
        if error or not code:
            return RedirectResponse("/google?msg=" + urllib.parse.quote("Sign-in cancelled (%s)." % (error or "no code")), 303)
        if not state or state != request.cookies.get("g_state"):
            return RedirectResponse("/google?msg=" + urllib.parse.quote("Sign-in expired; please try again."), 303)
        cl = client(db, A.FER)
        try:
            d = _post("https://oauth2.googleapis.com/token", {"client_id": cl["client_id"], "client_secret": cl["client_secret"],
                                                              "code": code, "redirect_uri": REDIRECT, "grant_type": "authorization_code"})
        except Exception as ex:
            return RedirectResponse("/google?msg=" + urllib.parse.quote("Google refused the sign-in (%s)." % str(ex)[:60]), 303)
        rt = d.get("refresh_token")
        if not rt:
            return RedirectResponse("/google?msg=" + urllib.parse.quote("Google didn't give a lasting sign-in. Disconnect at myaccount.google.com/permissions and try again."), 303)
        if state.startswith("yt."):
            try:
                with urllib.request.urlopen(urllib.request.Request("https://www.googleapis.com/youtube/v3/channels?part=snippet&mine=true",
                                            headers={"Authorization": "Bearer " + d["access_token"]}), timeout=15) as r:
                    items = json.load(r).get("items", [])
            except Exception as ex:
                items, m = [], "YouTube didn't answer (%s)." % str(ex)[:60]
            else:
                m = "That account has no YouTube channel. Connect again and pick the channel (Brand Account) on the second screen."
            if items:
                ch = items[0]
                title = ch["snippet"]["title"] + ((" (" + ch["snippet"]["customUrl"] + ")") if ch["snippet"].get("customUrl") else "")
                _put(db, A.FER, YT_PREFIX + ch["id"], title, rt)
                _cache.pop(YT_PREFIX + ch["id"], None)
                m = "Connected %s. Analytics arrive with the next daily run." % title
            r = RedirectResponse("/google?msg=" + urllib.parse.quote(m) + "#yt", 303)
            r.delete_cookie("g_state")
            return r
        email = ""
        try:
            with urllib.request.urlopen(urllib.request.Request("https://openidconnect.googleapis.com/v1/userinfo",
                                        headers={"Authorization": "Bearer " + d["access_token"]}), timeout=15) as r:
                email = json.load(r).get("email", "")
        except Exception:
            pass
        _put(db, A.FER, TOKEN, email, rt)
        _cache.pop(TOKEN, None)
        got = d.get("scope", "")
        miss = [s.rsplit("/", 1)[-1] for s in SCOPES[2:] if s not in got]
        m = "Signed in." + (" Some access wasn't granted: %s. Sign in again and tick every box." % ", ".join(miss) if miss else "")
        r = RedirectResponse("/google?msg=" + urllib.parse.quote(m), 303)
        r.delete_cookie("g_state")
        return r

    @app.post("/google/disconnect")
    def disconnect():
        _, rt = _get(db, A.FER, TOKEN)
        if rt:
            try:
                _post("https://oauth2.googleapis.com/revoke", {"token": rt})
            except Exception:
                pass
        with db() as c:
            c.execute("delete from secrets where name=%s", (TOKEN,))
        _cache.pop(TOKEN, None)
        return RedirectResponse("/google?msg=" + urllib.parse.quote("Disconnected."), 303)
