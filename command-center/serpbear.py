"""Send keys to SerpBear so they live in one place (Keys). Logs in with 'SerpBear login (server)' from Keys.
SerpBear only takes settings through a logged-in session (its API key can't change settings)."""
import json, urllib.request, urllib.parse

BASE = "http://YOUR-SERVER-IP:3013"
LOGIN = "SerpBear login (server)"


def _session(db, fer):
    with db() as c:
        r = c.execute("select username, secret_enc from secrets where name=%s", (LOGIN,)).fetchone()
    if not r or not r["secret_enc"]:
        raise RuntimeError("no SerpBear login saved in Keys")
    pw = fer.decrypt(r["secret_enc"].encode()).decode()
    req = urllib.request.Request(BASE + "/api/login", data=json.dumps({"username": r["username"], "password": pw}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as res:
        return "; ".join(h.split(";")[0] for h in res.headers.get_all("Set-Cookie") or [])


def update(db, fer, changes: dict):
    """Change some SerpBear settings. Returns (ok, message)."""
    try:
        ck = _session(db, fer)
        with urllib.request.urlopen(urllib.request.Request(BASE + "/api/settings", headers={"Cookie": ck}), timeout=15) as r:
            st = json.load(r)["settings"]
        st.update(changes)
        st.pop("available_scrapers", None)
        st.pop("failed_queue", None)
        req = urllib.request.Request(BASE + "/api/settings", data=json.dumps({"settings": st}).encode(),
                                     headers={"Content-Type": "application/json", "Cookie": ck}, method="PUT")
        with urllib.request.urlopen(req, timeout=20) as r:
            r.read()
        return True, "sent to SerpBear"
    except Exception as e:
        return False, "couldn't send to SerpBear (%s)" % str(e)[:80]


def check(db, fer):
    """What SerpBear has now, without the secret values."""
    ck = _session(db, fer)
    with urllib.request.urlopen(urllib.request.Request(BASE + "/api/settings", headers={"Cookie": ck}), timeout=15) as r:
        st = json.load(r)["settings"]
    return {"scraper": st.get("scraper_type"), "key_set": bool(st.get("scaping_api")),
            "search_console": bool(st.get("search_console_client_email") and st.get("search_console_private_key"))}


class SB:
    """Logged-in SerpBear session for the rankings box."""

    def __init__(self, db, fer):
        self.ck = _session(db, fer)

    def call(self, method, path, body=None):
        req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                     headers={"Content-Type": "application/json", "Cookie": self.ck}, method=method)
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.load(r)

    def domains(self):
        return [d["domain"] for d in self.call("GET", "/api/domains").get("domains", [])]

    def add_domain(self, d):
        self.call("POST", "/api/domains", {"domains": [d]})

    def keywords(self, d):
        return self.call("GET", "/api/keywords?domain=" + urllib.parse.quote(d)).get("keywords", [])

    def add_keywords(self, d, words, city=""):
        kws = [{"keyword": w, "device": "desktop", "country": "US", "domain": d, "tags": "", "city": city} for w in words]
        return self.call("POST", "/api/keywords", {"keywords": kws})

    def remove(self, ids):
        self.call("DELETE", "/api/keywords?id=" + ",".join(str(int(i)) for i in ids))


def serper_credits(db, fer):
    try:
        with db() as c:
            r = c.execute("select secret_enc from secrets where name='Serper API key (for SerpBear)'").fetchone()
        k = fer.decrypt(r["secret_enc"].encode()).decode().strip()
        req = urllib.request.Request("https://google.serper.dev/account", headers={"X-API-KEY": k})
        with urllib.request.urlopen(req, timeout=15) as res:
            return json.load(res).get("balance")
    except Exception:
        return None
