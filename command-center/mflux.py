"""Small Miniflux API client for the Command Center. Token comes from Keys ('Miniflux API key'), never printed."""
import json, urllib.request, urllib.parse

BASE = "http://YOUR-SERVER-IP:3014"
KEYNAME = "Miniflux API key"


def token(db, fer):
    try:
        with db() as c:
            r = c.execute("select secret_enc from secrets where name=%s", (KEYNAME,)).fetchone()
        return fer.decrypt(r["secret_enc"].encode()).decode().strip() if r and r["secret_enc"] else ""
    except Exception:
        return ""


class MF:
    def __init__(self, tok):
        self.tok = tok

    def call(self, method, path, body=None):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(BASE + path, data=data, method=method,
                                     headers={"X-Auth-Token": self.tok, "Content-Type": "application/json", "User-Agent": "command-center"})
        with urllib.request.urlopen(req, timeout=25) as r:
            b = r.read()
            return json.loads(b) if b else None

    def category(self, title, create=False):
        for c in self.call("GET", "/v1/categories") or []:
            if c["title"].lower() == title.lower():
                return c["id"]
        return self.call("POST", "/v1/categories", {"title": title})["id"] if create else None

    def feeds(self, title):
        cid = self.category(title)
        return (self.call("GET", "/v1/categories/%d/feeds" % cid) or []) if cid else []

    def add(self, title, url):
        """Add a feed (or a website: Miniflux finds its feed). Returns (ok, message)."""
        cid = self.category(title, create=True)
        try:
            found = self.call("POST", "/v1/discover", {"url": url}) or []
        except Exception:
            found = []
        feed_url = found[0]["url"] if found else url
        try:
            fid = self.call("POST", "/v1/feeds", {"feed_url": feed_url, "category_id": cid})["feed_id"]
            q = news_query(feed_url)
            if q:
                self.call("PUT", "/v1/feeds/%d" % fid, {"title": "News: " + q})
            return True, "Added"
        except urllib.error.HTTPError as e:
            try:
                msg = json.loads(e.read()).get("error_message", "")
            except Exception:
                msg = ""
            if "already" in msg.lower():
                return True, "Already added"
            return False, msg or "Miniflux couldn't read a feed there"
        except Exception as e:
            return False, str(e)[:80]

    def remove(self, feed_id):
        self.call("DELETE", "/v1/feeds/%d" % int(feed_id))


def news_url(query):
    return "https://news.google.com/rss/search?" + urllib.parse.urlencode({"q": query + " when:7d", "hl": "en-US", "gl": "US", "ceid": "US:en"})


def news_query(url):
    if not url.startswith("https://news.google.com/rss/search?"):
        return ""
    q = urllib.parse.parse_qs(urllib.parse.urlparse(url).query).get("q", [""])[0]
    return q.replace(" when:7d", "").strip()
