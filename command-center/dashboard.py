import urllib.request, urllib.error, socket
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from zoneinfo import ZoneInfo
from html import escape as e
from fastapi import Form
from fastapi.responses import HTMLResponse, RedirectResponse

TS = "https://hal9000-admin.YOUR-TAILNET.ts.net"
# name, icon, what it does, internal check (host, port, path), public port, public path
TOOLS = [
 ("SearXNG", "&#128269;", "Private web search", ("searxng", 8080, "/"), 8087, "/"),
 ("n8n", "&#9881;&#65039;", "Automations", ("n8n", 5678, "/healthz"), 5678, "/"),
 ("Changedetection", "&#128065;", "Page change watcher", ("changedetection", 5000, "/"), 5010, "/"),
 ("Uptime Kuma", "&#128154;", "Uptime monitors", ("uptime-kuma", 3001, "/"), 3011, "/"),
 ("Umami", "&#128200;", "Site analytics", ("umami", 3000, "/"), 3012, "/"),
 ("SerpBear", "&#127941;", "Google rank tracking", ("serpbear", 3000, "/"), 3013, "/"),
 ("Miniflux", "&#128240;", "Feeds and news", ("miniflux", 8080, "/healthcheck"), 3014, "/"),
 ("Glance", "&#129517;", "Daily dashboard", ("glance", 8080, "/"), 3015, "/"),
 ("SEOnaut", "&#129657;", "Site audit", ("seonaut", 9000, "/"), 3016, "/"),
 ("Crawl4AI", "&#128376;&#65039;", "Page crawler", ("crawl4ai", 11235, "/health"), 11235, "/playground"),
 ("Postgres", "&#128451;&#65039;", "Research database", ("postgres", 5432, None), None, None),
]

CSS2 = """
.g{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;margin:10px 0}
.t{display:block;background:linear-gradient(135deg,#232a35,#1a1f28);border-radius:12px;padding:12px;color:#eee;text-decoration:none;border:1px solid #2c3442}
.t b{font-size:15px}.t .m{margin-top:2px}.dot{display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:6px}
.up{background:#3ddc84}.dn{background:#ff5252}
.s{background:linear-gradient(135deg,#1f3a2e,#18262a);border-radius:12px;padding:12px;border:1px solid #2c4a3c}
.s .n{font-size:28px;font-weight:700}.s .l{color:#9fb;font-size:12px}
.bar{height:10px;border-radius:5px;background:#3ddc84;display:inline-block}.bar.b2{background:#6a7a90}
.row{display:flex;align-items:center;gap:8px;margin:4px 0;font-size:13px}.row .k{width:130px;flex:none;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
h2.sec{margin:20px 0 6px;font-size:16px;color:#9cf;text-transform:uppercase;letter-spacing:.06em}
.day{display:flex;align-items:flex-end;gap:3px;height:90px}.day div{flex:1;display:flex;flex-direction:column;justify-content:flex-end;min-width:0}
.day span{display:block;border-radius:3px 3px 0 0}
a.vid{color:#eee;text-decoration:none}a.vid:hover{color:#9cf}
"""

def register(app, page, db, keytitles, sites_load, runs_summary=None, tz="America/Phoenix"):
    # drop the old pages this replaces
    drop = {("/", "GET"), ("/settings", "GET"), ("/settings", "POST"), ("/status", "GET"), ("/tools", "GET")}
    app.router.routes = [r for r in app.router.routes
                         if not any((getattr(r, "path", ""), m) in drop for m in getattr(r, "methods", set()))]

    def q(sql):
        try:
            with db() as c:
                return c.execute(sql).fetchall()
        except Exception:
            return []

    def check(t):
        name, _, _, chk, *_ = t
        host, port, path = chk
        try:
            if path is None:
                socket.create_connection((host, port), timeout=2).close()
                return True
            urllib.request.urlopen("http://%s:%d%s" % (host, port, path), timeout=2)
            return True
        except urllib.error.HTTPError:
            return True
        except Exception:
            return False

    @app.get("/")
    def dashboard():
        with ThreadPoolExecutor(12) as ex:
            ups = list(ex.map(check, TOOLS))
        now = datetime.now(ZoneInfo(tz))
        n = lambda sql: (q(sql) or [{"n": 0}])[0].get("n", 0)
        topics = n("select count(*) n from research.topics")
        items = n("select count(*) n from research.discovery_items")
        yt = n("select count(*) n from research.discovery_items where kind='youtube'")
        scored = n("select count(*) n from research.scores")
        events = n("select count(*) n from research.change_events")
        sites = sites_load()
        saved = {r["name"] for r in q("select name from secrets where secret_enc<>''")}
        need = keytitles()
        setd = {r["key"]: r["value"] for r in q("select key,value from settings")}

        b = "<h1>&#127968; SEO Command Center</h1><p class=m>%s &middot; refreshes every minute</p>" % now.strftime("%A %b %d, %I:%M %p")
        stats = [(len(sites), "Sites"), (topics, "Topics"), (items, "Items found"), (yt, "YouTube videos"), (scored, "Scored"),
                 (events, "Page changes"), ("%d/%d" % (sum(ups), len(ups)), "Tools up"), ("%d/%d" % (len([k for k in need if k in saved]), len(need)), "Keys saved")]
        b += "<div class=g>" + "".join("<div class=s><div class=n>%s</div><div class=l>%s</div></div>" % (v, l) for v, l in stats) + "</div>"

        b += "<h2 class=sec>Tools</h2><div class=g>"
        for (name, icon, desc, chk, pport, ppath), up in zip(TOOLS, ups):
            inner = "<b>%s %s</b><div class=m>%s</div><div class=m><span class='dot %s'></span>%s</div>" % (icon, e(name), e(desc), "up" if up else "dn", "up" if up else "DOWN")
            if pport:
                b += "<a class=t href='%s:%d%s' target=_blank rel=noopener>%s</a>" % (TS, pport, ppath, inner)
            else:
                b += "<div class=t>%s</div>" % inner
        b += "</div>"

        days = q("select discovered_at::date d, kind, count(*) c from research.discovery_items where discovered_at > now()-interval '14 days' group by 1,2 order by 1")
        if days:
            byd = {}
            for r in days:
                byd.setdefault(str(r["d"]), {"yt": 0, "o": 0})["yt" if r["kind"] == "youtube" else "o"] += r["c"]
            mx = max(v["yt"] + v["o"] for v in byd.values()) or 1
            b += "<h2 class=sec>Items found per day</h2><div class=card><div class=day>"
            for d, v in byd.items():
                b += "<div title='%s: %d YouTube, %d other'><span style='height:%dpx;background:#6a7a90'></span><span style='height:%dpx;background:#3ddc84'></span></div>" % (
                    d, v["yt"], v["o"], int(80 * v["o"] / mx), int(80 * v["yt"] / mx))
            b += "</div><div class=m><span style='color:#3ddc84'>&#9632;</span> YouTube &nbsp; <span style='color:#6a7a90'>&#9632;</span> trending news</div></div>"

        vids = q("select title,url,raw->>'channel' ch,(raw->>'views')::bigint v from research.discovery_items where kind='youtube' order by v desc nulls last limit 8")
        b += "<h2 class=sec>Top YouTube videos found</h2><div class=card>"
        if vids:
            for r in vids:
                b += "<div style='margin:6px 0'><a class=vid href='%s' target=_blank rel=noopener>%s</a><div class=m>%s &middot; %s views</div></div>" % (
                    e(r["url"]), e((r["title"] or "")[:90]), e(r["ch"] or ""), format(r["v"] or 0, ","))
        else:
            b += "<span class=m>Nothing yet. The first YouTube results arrive with the next 05:15 run.</span>"
        b += "</div>"

        tp = q("select site, count(*) c from research.topics group by site order by c desc limit 8")
        if tp:
            mx = max(r["c"] for r in tp)
            b += "<h2 class=sec>Topics per site</h2><div class=card>"
            for r in tp:
                b += "<div class=row><span class=k>%s</span><span class=bar style='width:%d%%'></span><span class=m>%d</span></div>" % (e(r["site"] or ""), max(3, int(60 * r["c"] / mx)), r["c"])
            b += "</div>"

        sc = q("select d.title,d.url,d.kind,s.score from research.scores s join research.discovery_items d on d.id=s.item_id where d.kind<>'trend_news' order by s.score desc limit 8")
        b += "<h2 class=sec>Top scored ideas</h2><div class=card>"
        if sc:
            for r in sc:
                b += "<div style='margin:6px 0'><a class=vid href='%s' target=_blank rel=noopener>%s</a><div class=m>%s &middot; score %s</div></div>" % (e(r["url"]), e((r["title"] or "")[:90]), e(r["kind"]), round(float(r["score"]), 2))
        else:
            b += "<span class=m>Scores for YouTube finds show up after the next daily run.</span>"
        b += "</div>"

        ev = q("select seen_at, watch_url, change_type from research.change_events order by seen_at desc limit 6")
        b += "<h2 class=sec>Latest page changes</h2><div class=card>"
        b += "".join("<div class=m>%s &middot; %s</div>" % (e(str(r["seen_at"])[:16]), e(str(r["watch_url"])[:70])) for r in ev) if ev else "<span class=m>None yet. Add watches in Changedetection.</span>"
        b += "</div>"

        runs = runs_summary() if runs_summary else []
        if runs:
            b += "<h2 class=sec>Latest runs</h2><div class=card>"
            for r in runs:
                col = {"ok": "#3ddc84", "failed": "#ff5252", "running": "#ffb74d"}.get(r["status"], "#999")
                b += "<div class=m>%s &middot; %s &middot; <span style='color:%s'>%s</span></div>" % (
                    e(r["started"].astimezone(ZoneInfo(tz)).strftime("%a %I:%M %p")), e(r["name"]), col, e(r["status"]))
            b += "<p><a href=/automations>Automations &rarr;</a> &middot; summary email to %s</p></div>" % e(setd.get("alert_email") or "nobody yet")
        else:
            try:
                log = "".join(open("/data/daily.log").readlines()[-6:])
            except Exception:
                log = "log not readable"
            b += "<h2 class=sec>Daily job</h2><div class=card><div class=m>Runs at %s &middot; emails a summary to %s</div><pre>%s</pre><a href=/automations>Automations &rarr;</a></div>" % (
                e(setd.get("daily_run_time", "05:15")), e(setd.get("alert_email") or "nobody yet"), e(log))

        miss = [k for k in need if k not in saved]
        if miss:
            b += "<h2 class=sec>Still to set up</h2><div class=card>" + "".join("<div>&#9744; %s</div>" % e(k) for k in miss) + "<p><a href=/keys>Open Keys &rarr;</a></p></div>"
        html = page("Dashboard", b).body.decode().replace("<style>", "<meta http-equiv=refresh content=60><style>" + CSS2, 1)
        return HTMLResponse(html)

    @app.get("/settings")
    def hub():
        ns = len(sites_load())
        nk = len([r for r in q("select 1 from secrets where secret_enc<>''")])
        nn = (q("select count(*) n from notes") or [{"n": 0}])[0]["n"]
        tiles = [("/automations", "&#9201;", "Automations", "Jobs, schedules and run history"),
                 ("/sites", "&#127760;", "Sites", "%d sites and their seed topics" % ns),
                 ("/keys", "&#128273;", "Keys and logins", "%d saved, with links and steps to get each one" % nk),
                 ("/settings/general", "&#128295;", "General settings", "Alert email, daily run time, limits"),
                 ("/notes", "&#128221;", "Notes", "%d notes" % nn)]
        b = "<h1>&#9881; Settings</h1><div class=g>" + "".join(
            "<a class=t href='%s'><b>%s %s</b><div class=m>%s</div></a>" % (h, i, t, d) for h, i, t, d in tiles) + "</div>"
        b += "<p><a href=/logout>Log out</a></p>"
        return page("Settings hub", b)

    @app.post("/settings/general")
    def general_save(key: str = Form(...), value: str = Form("")):
        if not key.startswith("_"):
            with db() as c:
                c.execute("insert into settings(key,value) values(%s,%s) on conflict(key) do update set value=excluded.value", (key, value))
        return RedirectResponse("/settings/general", 303)

    @app.get("/status")
    @app.get("/tools")
    def old():
        return RedirectResponse("/", 303)
