import urllib.request, urllib.error
from html import escape as e

SERVICES = [("SearXNG", "searxng", 8080, "/"), ("n8n", "n8n", 5678, "/healthz"), ("Changedetection", "changedetection", 5000, "/"),
            ("Uptime Kuma", "uptime-kuma", 3001, "/"), ("Umami", "umami", 3000, "/"), ("SerpBear", "serpbear", 3000, "/"),
            ("Miniflux", "miniflux", 8080, "/healthcheck"), ("Glance", "glance", 8080, "/"), ("SEOnaut", "seonaut", 9000, "/"),
            ("Crawl4AI", "crawl4ai", 11235, "/health")]

DONE = """Search stack up on hal9000: SearXNG, Crawl4AI, n8n, Changedetection, Postgres 17 with nightly backups, Uptime Kuma, Umami, SerpBear, Miniflux, Glance, SEOnaut.
Daily job at 05:15 runs discover, enrich and score into the research schema.
Changedetection events route through n8n into research.change_events.
Browser extensions installed: vidIQ, TubeBuddy, SEOquake, Detailed SEO.
YouTube Data API key saved and tested (Dec 12).
Rumble reading method documented; free-tool research report written.
This Command Center page built (Dec 12)."""

def up(host, port, path):
    try:
        urllib.request.urlopen("http://%s:%d%s" % (host, port, path), timeout=2)
        return True
    except urllib.error.HTTPError:
        return True
    except Exception:
        return False

def q(db, sql):
    try:
        with db() as c:
            return c.execute(sql).fetchall()
    except Exception as ex:
        return [{"error": str(ex)[:120]}]

def register(app, page, db):
    @app.get("/status")
    def status():
        b = "<h1>Status</h1><div class=card><h2>Services</h2>"
        for n, h, p, path in SERVICES:
            ok = up(h, p, path)
            b += "%s %s<br>" % ("&#9989;" if ok else "&#10060;", e(n))
        b += "</div><div class=card><h2>Collected so far</h2>"
        for label, tbl in [("Topics", "topics"), ("Discovered items", "discovery_items"), ("Scored items", "scores"),
                           ("Change events", "change_events"), ("Audit runs", "audit_runs")]:
            r = q(db, "select count(*) n from research.%s" % tbl)[0]
            b += "%s: %s<br>" % (e(label), r.get("n", r.get("error")))
        b += "<br><span class=m>Enrichment queue:</span> "
        b += ", ".join("%s %s" % (e(str(r.get("status"))), r.get("n")) for r in q(db, "select status, count(*) n from research.enrichment_queue group by status")) + "</div>"
        rows = q(db, "select d.title, d.url, s.score from research.scores s join research.discovery_items d on d.id=s.item_id order by s.score desc limit 15")
        b += "<div class=card><h2>Top scored ideas</h2>"
        for r in rows:
            if "error" in r:
                b += e(r["error"])
                break
            b += "<div>%s <b>%s</b><br><a class=m href='%s'>%s</a></div><br>" % (e(str(r["title"] or "")[:90]), round(float(r["score"]), 2), e(r["url"] or ""), e((r["url"] or "")[:60]))
        b += "</div><div class=card><h2>Latest change events</h2>"
        for r in q(db, "select seen_at, watch_url, change_type from research.change_events order by seen_at desc limit 8") or [{}]:
            b += e(" ".join(str(v) for v in r.values()) or "none yet") + "<br>"
        b += "</div><div class=card><h2>Daily job log</h2><pre>"
        try:
            b += e("".join(open("/data/daily.log").readlines()[-12:]))
        except Exception:
            b += "log not readable"
        b += "</pre></div><div class=card><h2>What has been done</h2><pre>%s</pre></div>" % e(DONE)
        return page("Status", b)
