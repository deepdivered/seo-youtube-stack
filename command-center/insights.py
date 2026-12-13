"""Ideas, content pipeline, trends and outliers, site health.

Reads research.* (select only). Writes only cc.idea_marks and cc.pipeline.
"""
import json, sqlite3, statistics, urllib.parse
from datetime import datetime, date, timedelta
from zoneinfo import ZoneInfo
from html import escape as e
from fastapi import Form, Request
from fastapi.responses import RedirectResponse

TZ = ZoneInfo("America/Phoenix")
SERPBEAR_DB = "/data/serpbear/database.sqlite"
SEONAUT = "https://hal9000-admin.YOUR-TAILNET.ts.net:3016/"
CHANGEDET = "https://hal9000-admin.YOUR-TAILNET.ts.net:5010/"
SERPBEAR = "https://hal9000-admin.YOUR-TAILNET.ts.net:3013/"
CHANNELS = {"facebook": ("&#128101;", "Facebook post"), "blog": ("&#128221;", "Blog post / article"),
            "website": ("&#127760;", "Web page"), "newsletter": ("&#9993;&#65039;", "Newsletter"),
            "youtube": ("&#9654;&#65039;", "YouTube video"), "rumble": ("&#127909;", "Rumble video"), "social": ("&#128172;", "Other social")}
WHY = {"youtube": "It's a video that already gets views, so a video on the same angle can compete.",
       "rumble": "It's doing well on Rumble this week, so a video on the angle fits Rumble and YouTube.",
       "facebook": "It's fresh, so a quick Facebook post while it's current gets the most reach.",
       "blog": "It's in-depth and on one of your seed topics, so it suits a full blog post or article.",
       "newsletter": "It's related to your topics but not urgent, so it fits a newsletter round-up."}
STAGES = [("planned", "Planned"), ("drafting", "Drafting"), ("published", "Published")]
NOTES = {"theheiserteam.com": "BoldTrail site: it blocks the server, so audits can't run. Use the browser extensions and Search Console."}

SCHEMA = """
create table if not exists idea_marks(item_id bigint primary key, decision text not null, updated timestamptz default now());
create table if not exists pipeline(id serial primary key, item_id bigint unique, site text not null default '',
  title text not null, channel text not null default 'website', stage text not null default 'planned', due date,
  notes text not null default '', published_url text not null default '', created timestamptz default now(),
  updated timestamptz default now());
"""

CSS = """<style>
.pills{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.pills a{padding:6px 10px;border-radius:14px;background:#262626;text-decoration:none;font-size:14px}
.pills a.on{background:#2a6;color:#fff}
.it{background:#1c1c1c;border-radius:8px;padding:10px 12px;margin:8px 0}.it .t{font-weight:600;color:#eee;text-decoration:none}
.tag{display:inline-block;font-size:12px;padding:1px 7px;border-radius:9px;background:#2c3442;color:#cde;margin-right:4px}
.acts{display:flex;gap:6px;margin-top:6px}.acts form{flex:1;margin:0}.acts button{padding:6px;font-size:14px;margin:0}
.b-use{background:#2a6}.b-later{background:#7a5}.b-skip{background:#555}.b-clear{background:#333}
.cols{display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));gap:10px}.col{background:#161a20;border-radius:10px;padding:8px}
.cal{display:grid;grid-template-columns:repeat(7,1fr);gap:3px;font-size:12px}.cal div{background:#1c1c1c;min-height:58px;border-radius:4px;padding:3px;overflow:hidden}
.cal .h{min-height:0;background:none;text-align:center;color:#999}.cal .x{background:#121212}.cal .today{outline:1px solid #2a6}
.cal a{display:block;color:#cde;text-decoration:none;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
table.k{width:100%;border-collapse:collapse;font-size:14px}table.k td,table.k th{padding:5px 4px;border-bottom:1px solid #2a2a2a;text-align:left}
table.k th{color:#999;font-weight:500}.up{color:#3ddc84}.dn{color:#ff7272}.over{color:#ff7272}
h2.sec{margin:20px 0 6px;font-size:16px;color:#9cf;text-transform:uppercase;letter-spacing:.06em}
</style>"""


def today():
    return datetime.now(TZ).date()


def qs(**kw):
    return urllib.parse.urlencode({k: v for k, v in kw.items() if v not in (None, "")})


def age_txt(t):
    if not t:
        return ""
    h = (datetime.now(TZ) - t).total_seconds() / 3600
    return "%dh ago" % h if h < 48 else "%dd ago" % (h // 24)


def num(n):
    n = int(n or 0)
    return "%.1fM" % (n / 1e6) if n >= 1e6 else "%.1fK" % (n / 1e3) if n >= 1e4 else format(n, ",")


def register(app, page, db, sites_load):
    for attempt in range(30):
        try:
            with db() as c:
                c.execute(SCHEMA)
            break
        except Exception:
            if attempt == 29:
                raise
            import time
            time.sleep(2)

    def q(sql, args=()):
        try:
            with db() as c:
                return c.execute(sql, args).fetchall()
        except Exception:
            return []

    def seed_map():
        m = {}
        for site, cfg in sites_load().items():
            for s in cfg.get("seeds", []):
                m.setdefault(s.lower(), set()).add(site)
        return m

    def enrich_row(r, smap):
        raw = r.get("raw") or {}
        f = r.get("factors") or {}
        seeds = list(f.get("matched_seeds") or [])
        if raw.get("seed") and raw["seed"].lower() not in seeds:
            seeds.append(raw["seed"].lower())
        sites = set()
        if r.get("tsite") and r["tsite"] != "_global":
            sites.add(r["tsite"])
        if raw.get("site"):
            sites.add(raw["site"])
        for s in seeds:
            sites |= smap.get(s, set())
        r["seeds"], r["sites"] = seeds, sorted(sites)
        words = ((raw.get("enriched") or {}) if isinstance(raw.get("enriched"), dict) else {}).get("words", 0)
        hrs = (datetime.now(TZ) - r["discovered_at"]).total_seconds() / 3600 if r.get("discovered_at") else 999
        if r["kind"] in ("youtube", "competitor"):
            r["fits"], r["also"] = "youtube", ["rumble", "facebook"]
        elif r["kind"] == "rumble":
            r["fits"], r["also"] = "rumble", ["youtube", "facebook"]
        elif r["kind"] == "competitor_page":
            r["fits"], r["also"] = "blog", ["website", "facebook", "newsletter"]
        elif r["kind"] == "yt_search":
            r["fits"], r["also"] = "youtube", ["rumble", "blog"]
        elif r["kind"] == "gsc":
            r["fits"], r["also"] = "website", ["blog", "youtube"]
        elif hrs < 72:
            r["fits"], r["also"] = "facebook", ["newsletter"]
        elif seeds and words >= 800:
            r["fits"], r["also"] = "blog", ["website", "facebook", "newsletter"]
        else:
            r["fits"], r["also"] = "newsletter", ["facebook"]
        return r

    BASE = ("select d.id,d.kind,d.url,d.title,d.source,d.raw,d.discovered_at,d.topic_id,t.site tsite,t.keyword,"
            "s.score,s.factors,m.decision from research.discovery_items d left join research.topics t on t.id=d.topic_id "
            "left join lateral (select score,factors from research.scores where item_id=d.id order by scored_at desc limit 1) s on true "
            "left join idea_marks m on m.item_id=d.id ")

    def items(where="where d.discovered_at > now()-interval '90 days'", args=(), limit=1000):
        smap = seed_map()
        return [enrich_row(dict(r), smap) for r in q(BASE + where + " order by s.score desc nulls last, d.discovered_at desc limit %d" % limit, args)]

    def mark_buttons(i, back, cur):
        h = "<div class=acts>"
        for d, lbl in (("use", "&#9989; Use"), ("later", "&#128338; Later"), ("skip", "&#10006; Skip")):
            if cur == d:
                d, lbl = "clear", "Undo " + lbl.split(" ", 1)[1]
            h += "<form method=post action=/ideas/%d/mark><input type=hidden name=decision value=%s><input type=hidden name=back value='%s'><button class=b-%s>%s</button></form>" % (
                i, d, e(back), d, lbl)
        return h + "</div>"

    def item_card(r, back):
        raw = r["raw"] or {}
        ch = CHANNELS[r["fits"]]
        meta = []
        if r["kind"] in ("youtube", "competitor", "rumble"):
            meta.append("%s views" % num(raw.get("views")))
            if raw.get("channel"):
                meta.append(e(raw["channel"]))
        else:
            meta.append(e(raw.get("source") or r.get("source") or ""))
        meta.append(age_txt(r["discovered_at"]))
        tags = "".join("<span class=tag>%s</span>" % e(s) for s in r["sites"]) or "<span class=tag>no site match</span>"
        dec = {"use": " &#9989;", "later": " &#128338;", "skip": " &#10006;"}.get(r["decision"], "")
        return ("<div class=it><a class=t href=/ideas/%d>%s</a>%s<div class=m>%s &middot; score %s &middot; best as: %s %s</div><div>%s</div>%s</div>" % (
            r["id"], e((r["title"] or r["url"])[:140]), dec, " &middot; ".join(x for x in meta if x),
            round(float(r["score"]), 1) if r["score"] is not None else "&ndash;", ch[0], ch[1], tags, mark_buttons(r["id"], back, r["decision"])))

    # ---------------- Ideas ----------------
    @app.get("/ideas")
    def ideas(request: Request, site: str = "", kind: str = "", show: str = "new", sort: str = "score", allnews: int = 0):
        back = "/ideas?" + request.url.query
        rows = items()
        if not allnews:
            rows = [r for r in rows if r["sites"]]
        if site:
            rows = [r for r in rows if site in r["sites"]]
        if kind:
            rows = [r for r in rows if r["kind"] == kind]
        if show == "new":
            rows = [r for r in rows if not r["decision"]]
        elif show in ("use", "later", "skip"):
            rows = [r for r in rows if r["decision"] == show]
        if sort == "newest":
            rows.sort(key=lambda r: r["discovered_at"], reverse=True)
        elif sort == "views":
            rows.sort(key=lambda r: int((r["raw"] or {}).get("views") or 0), reverse=True)
        cur = dict(site=site, kind=kind, show=show, sort=sort, allnews=allnews or "")

        def pills(key, opts):
            return "<div class=pills>" + "".join("<a class='%s' href='/ideas?%s'>%s</a>" % (
                "on" if str(cur[key]) == str(v) else "", qs(**dict(cur, **{key: v})), l) for v, l in opts) + "</div>"

        b = CSS + "<h1>&#128161; Ideas</h1><p class=m>Mark what you'll use; Use puts it on the <a href=/pipeline>pipeline</a>. Skips are hidden from this list.</p>"
        b += pills("site", [("", "All sites")] + [(s, s) for s in sites_load()])
        b += pills("show", [("new", "To review"), ("use", "Using"), ("later", "Later"), ("skip", "Skipped"), ("all", "All")])
        b += pills("kind", [("", "All kinds"), ("youtube", "YouTube"), ("competitor", "Competitors"), ("rumble", "Rumble"), ("competitor_page", "Competitor pages"), ("feed", "Feeds"), ("gsc", "Your searches"), ("yt_search", "Your YouTube searches"), ("trend_news", "News")])
        b += pills("sort", [("score", "Top score"), ("newest", "Newest"), ("views", "Most views")])
        b += "<p class=m>%d idea%s &middot; <a href='/ideas?%s'>%s</a></p>" % (
            len(rows), "" if len(rows) == 1 else "s", qs(**dict(cur, allnews="" if allnews else 1)), "hide news that matches no site" if allnews else "include news that matches no site")
        b += "".join(item_card(r, back) for r in rows[:100]) or "<div class=card>Nothing here. The daily research job adds new ideas each morning.</div>"
        if len(rows) > 100:
            b += "<p class=m>Showing the first 100.</p>"
        return page("Ideas", b)

    @app.post("/ideas/{i}/mark")
    def mark(i: int, decision: str = Form(...), back: str = Form("/ideas")):
        if not back.startswith("/") or back.startswith("//") or "\\" in back:
            back = "/ideas"
        with db() as c:
            if decision == "clear":
                c.execute("delete from idea_marks where item_id=%s", (i,))
                c.execute("delete from pipeline where item_id=%s and stage='planned' and notes='' and due is null", (i,))
            elif decision in ("use", "later", "skip"):
                c.execute("insert into idea_marks(item_id,decision) values(%s,%s) on conflict(item_id) do update set decision=excluded.decision, updated=now()", (i, decision))
        if decision == "use":
            r = items("where d.id=%s", (i,), 1)
            if r:
                r = r[0]
                with db() as c:
                    c.execute("insert into pipeline(item_id,site,title,channel) values(%s,%s,%s,%s) on conflict(item_id) do nothing",
                              (i, r["sites"][0] if r["sites"] else "", (r["title"] or r["url"])[:300], r["fits"]))
        return RedirectResponse(back, 303)

    @app.get("/ideas/{i}")
    def idea(i: int):
        rs = items("where d.id=%s", (i,), 1)
        if not rs:
            return RedirectResponse("/ideas", 303)
        r = rs[0]
        raw, f = r["raw"] or {}, r["factors"] or {}
        en = raw.get("enriched") if isinstance(raw.get("enriched"), dict) else {}
        b = CSS + "<p><a href=/ideas>&larr; Ideas</a></p><h1>%s</h1>" % e(r["title"] or r["url"])
        b += "<p><a href='%s' target=_blank rel=noopener>Open the source &#8599;</a> <span class=m>%s &middot; found %s</span></p>" % (
            e(r["url"]), e(raw.get("source") or r.get("source") or ""), age_txt(r["discovered_at"]))
        if en.get("description"):
            b += "<div class=card>%s<div class=m>%s words on the page</div></div>" % (e(en["description"]), num(en.get("words")))
        ch = CHANNELS[r["fits"]]
        if r["kind"] == "yt_search":
            b += ("<div class=card>&#128269; <b>People typed &ldquo;%s&rdquo; into YouTube and found you</b> (%s views in 28 days). "
                  "YouTube already links you to this search. Another video aimed at exactly these words is the easiest win: put them at the start "
                  "of the title, say them early, and link it from your older video on the topic.</div>") % (e(raw.get("query", "")), num(raw.get("views")))
        if r["kind"] == "gsc":
            b += ("<div class=card>&#127919; <b>You're #%s on Google for &ldquo;%s&rdquo;</b> (%s people saw it in 28 days, %s clicked). "
                  "Page 1 starts at #10; the top 3 get most clicks. Strengthen <a href='%s' target=_blank rel=noopener>this page</a>: "
                  "use the exact words in its title and first heading, answer the search fully, and link to it from your other pages. "
                  "Or make a focused new page or video for it.</div>") % (
                e(raw.get("position")), e(raw.get("query", "")), num(raw.get("impressions")), num(raw.get("clicks")), e(raw.get("page", "")))
        if r["kind"] == "competitor_page":
            b += "<div class=card>&#128270; <b>%s just published this.</b> If it fits your goals, write your own, better version.</div>" % e(raw.get("competitor", ""))
        b += "<div class=card><b>Best as:</b> %s %s<div class=m>%s</div><div class=m>Also works as: %s</div><div>%s</div>%s</div>" % (
            ch[0], ch[1], WHY[r["fits"]], ", ".join("%s %s" % CHANNELS[x] for x in r["also"]),
            "".join("<span class=tag>%s</span>" % e(s) for s in r["sites"]), mark_buttons(i, "/ideas/%d" % i, r["decision"]))
        if r["kind"] in ("youtube", "competitor", "rumble"):
            pub = raw.get("published", "")[:10]
            b += "<div class=card><table class=k><tr><th>Views</th><th>Likes</th><th>Comments</th><th>Channel</th><th>Subscribers</th><th>Published</th></tr><tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr></table></div>" % (
                num(raw.get("views")), num(raw.get("likes")), num(raw.get("comments")), e(raw.get("channel") or ""),
                num(raw["subs"]) if raw.get("subs") else "&ndash;", e(pub))
        if r["score"] is not None:
            seeds = f.get("matched_seeds") or []
            sp = min(80, 40 * len(seeds))
            fresh = max(0, 15 - float(f.get("age_hours") or 0) / 8)
            b += "<h2 class=sec>Why it scored %s</h2><div class=card><table class=k>" % round(float(r["score"]), 1)
            b += "<tr><td>Matches your seed topics%s</td><td>+%d</td></tr>" % ((": " + e(", ".join(seeds))) if seeds else " (none)", sp)
            b += "<tr><td>Freshness (%s hours old when scored)</td><td>+%.1f</td></tr>" % (f.get("age_hours"), fresh)
            b += "<tr><td>Page was read</td><td>+%d</td></tr></table><div class=m>Scored by the simple rules in score.py. Real search volume comes later with Search Console.</div></div>" % (5 if f.get("enriched") else 0)
        seeds = r["seeds"]
        if seeds or r["topic_id"]:
            rel = items("where d.id<>%s and (d.topic_id=%s or d.raw->>'seed' = any(%s) or exists (select 1 from research.scores s2 where s2.item_id=d.id and s2.factors->'matched_seeds' ?| %s))",
                        (i, r["topic_id"], seeds or [""], seeds or [""]), 60)
            vids = sorted([x for x in rel if x["kind"] == "youtube"], key=lambda x: -int((x["raw"] or {}).get("views") or 0))[:8]
            news = [x for x in rel if x["kind"] != "youtube"][:6]
            if vids:
                b += "<h2 class=sec>Related YouTube videos</h2><div class=card>" + "".join(
                    "<div style='margin:6px 0'><a href=/ideas/%d>%s</a><div class=m>%s views &middot; %s</div></div>" % (
                        x["id"], e((x["title"] or "")[:100]), num((x["raw"] or {}).get("views")), e((x["raw"] or {}).get("channel") or "")) for x in vids) + "</div>"
            if news:
                b += "<h2 class=sec>Related news and pages</h2><div class=card>" + "".join(
                    "<div style='margin:6px 0'><a href=/ideas/%d>%s</a><div class=m>%s</div></div>" % (
                        x["id"], e((x["title"] or "")[:100]), age_txt(x["discovered_at"])) for x in news) + "</div>"
        p = q("select id,stage,channel from pipeline where item_id=%s", (i,))
        if p:
            b += "<p>On the pipeline as %s (%s). <a href=/pipeline/%d>Open the card &rarr;</a></p>" % (CHANNELS.get(p[0]["channel"], ("", p[0]["channel"]))[1], p[0]["stage"], p[0]["id"])
        return page("Idea", b)

    # ---------------- Pipeline ----------------
    def card_html(p):
        ic, nm = CHANNELS.get(p["channel"], ("", p["channel"]))
        due = ""
        if p["due"]:
            over = p["due"] < today() and p["stage"] != "published"
            due = "<span class='%s'>due %s</span>" % ("over" if over else "m", p["due"].strftime("%b %d"))
        i, st = p["id"], [s for s, _ in STAGES].index(p["stage"]) if p["stage"] in dict(STAGES) else 0
        mv = ""
        if st > 0:
            mv += "<form method=post action=/pipeline/%d/move><input type=hidden name=d value=-1><button class=s>&larr;</button></form>" % i
        if st < 2:
            mv += "<form method=post action=/pipeline/%d/move><input type=hidden name=d value=1><button>%s &rarr;</button></form>" % (i, STAGES[st + 1][1])
        return "<div class=it>%s <a class=t href=/pipeline/%d>%s</a><div class=m>%s &middot; %s %s</div><div class=acts>%s</div></div>" % (
            ic, i, e(p["title"][:120]), e(nm), e(p["site"] or "no site"), due, mv)

    @app.get("/pipeline")
    def pipeline(site: str = "", old: int = 0):
        rows = q("select * from pipeline order by due nulls last, updated desc")
        if site:
            rows = [r for r in rows if r["site"] == site]
        cutoff = datetime.now(TZ) - timedelta(days=30)
        b = CSS + "<h1>&#128203; Pipeline</h1><div class=pills><a href=/pipeline/calendar>&#128197; Calendar</a><a href=/pipeline/new>+ Add a card</a></div>"
        b += "<div class=pills>" + "".join("<a class='%s' href='/pipeline?%s'>%s</a>" % ("on" if site == v else "", qs(site=v), l)
                                         for v, l in [("", "All sites")] + [(s, s) for s in sites_load()]) + "</div><div class=cols>"
        for s, lbl in STAGES:
            cs = [r for r in rows if r["stage"] == s]
            hidden = 0
            if s == "published" and not old:
                keep = [r for r in cs if r["updated"] >= cutoff]
                hidden, cs = len(cs) - len(keep), keep
            b += "<div class=col><b>%s</b> <span class=m>%d</span>%s%s</div>" % (
                lbl, len(cs), "".join(card_html(r) for r in cs) or "<p class=m>Empty</p>",
                "<p class=m><a href='/pipeline?%s'>%d older</a></p>" % (qs(site=site, old=1), hidden) if hidden else "")
        b += "</div>"
        if not rows:
            b += "<p class=m>Mark ideas with Use on the <a href=/ideas>Ideas</a> page, or add a card yourself.</p>"
        return page("Pipeline", b)

    def pform(p, action):
        opt = lambda v, cur, l: "<option value='%s'%s>%s</option>" % (e(v), " selected" if v == cur else "", e(l))
        f = "<form method=post action='%s'>" % action
        f += "<label class=m>Title</label><input name=title required value='%s'>" % e(p.get("title", ""))
        f += "<label class=m>Site</label><select name=site>%s</select>" % "".join(opt(s, p.get("site", ""), s or "none") for s in [""] + list(sites_load()))
        f += "<label class=m>Channel</label><select name=channel>%s</select>" % "".join(opt(k, p.get("channel", "website"), v[1]) for k, v in CHANNELS.items())
        f += "<label class=m>Stage</label><select name=stage>%s</select>" % "".join(opt(k, p.get("stage", "planned"), v) for k, v in STAGES)
        f += "<label class=m>Due date</label><input type=date name=due value='%s'>" % (p["due"].isoformat() if p.get("due") else "")
        f += "<label class=m>Notes (angle, outline, keywords)</label><textarea name=notes rows=5>%s</textarea>" % e(p.get("notes", ""))
        f += "<label class=m>Published link</label><input name=published_url value='%s'>" % e(p.get("published_url", ""))
        return f + "<button>Save</button></form>"

    def pvals(title, site, channel, stage, due, notes, published_url):
        try:
            d = date.fromisoformat(due) if due else None
        except ValueError:
            d = None
        return (title.strip()[:300], site if site in sites_load() else "", channel if channel in CHANNELS else "website",
                stage if stage in dict(STAGES) else "planned", d, notes, published_url.strip())

    @app.get("/pipeline/new")
    def pnew_form():
        return page("New card", CSS + "<p><a href=/pipeline>&larr; Pipeline</a></p><h1>New card</h1><div class=card>%s</div>" % pform({}, "/pipeline/new"))

    @app.post("/pipeline/new")
    def pnew(title: str = Form(...), site: str = Form(""), channel: str = Form("website"), stage: str = Form("planned"),
             due: str = Form(""), notes: str = Form(""), published_url: str = Form("")):
        with db() as c:
            c.execute("insert into pipeline(title,site,channel,stage,due,notes,published_url) values(%s,%s,%s,%s,%s,%s,%s)",
                      pvals(title, site, channel, stage, due, notes, published_url))
        return RedirectResponse("/pipeline", 303)

    @app.get("/pipeline/calendar")
    def calendar(m: str = ""):
        try:
            first = date.fromisoformat(m + "-01") if m else today().replace(day=1)
        except ValueError:
            first = today().replace(day=1)
        nxt = (first + timedelta(days=32)).replace(day=1)
        prv = (first - timedelta(days=1)).replace(day=1)
        rows = q("select * from pipeline where due >= %s and due < %s order by due", (first, nxt))
        byd = {}
        for r in rows:
            byd.setdefault(r["due"], []).append(r)
        b = CSS + "<p><a href=/pipeline>&larr; Pipeline</a></p><h1>&#128197; %s</h1>" % first.strftime("%B %Y")
        b += "<div class=pills><a href='/pipeline/calendar?m=%s'>&larr; %s</a><a href=/pipeline/calendar>This month</a><a href='/pipeline/calendar?m=%s'>%s &rarr;</a></div>" % (
            prv.strftime("%Y-%m"), prv.strftime("%b"), nxt.strftime("%Y-%m"), nxt.strftime("%b"))
        b += "<div class=cal>" + "".join("<div class=h>%s</div>" % d for d in ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"])
        b += "<div class=x></div>" * first.weekday()
        d = first
        while d < nxt:
            b += "<div class='%s'><span class=m>%d</span>%s</div>" % ("today" if d == today() else "", d.day, "".join(
                "<a href=/pipeline/%d title='%s'>%s %s</a>" % (r["id"], e(r["title"]), CHANNELS.get(r["channel"], ("", ""))[0], e(r["title"][:30])) for r in byd.get(d, [])))
            d += timedelta(days=1)
        b += "</div>"
        nodate = q("select * from pipeline where due is null and stage<>'published' order by updated desc")
        over = q("select * from pipeline where due < current_date and stage<>'published' order by due")
        if over:
            b += "<h2 class=sec>Overdue</h2>" + "".join(card_html(r) for r in over)
        if nodate:
            b += "<h2 class=sec>No date yet</h2>" + "".join(card_html(r) for r in nodate)
        return page("Calendar", b)

    @app.get("/pipeline/{i}")
    def pedit(i: int):
        r = q("select * from pipeline where id=%s", (i,))
        if not r:
            return RedirectResponse("/pipeline", 303)
        r = r[0]
        b = CSS + "<p><a href=/pipeline>&larr; Pipeline</a></p><h1>Edit card</h1>"
        if r["item_id"]:
            b += "<p><a href=/ideas/%d>See the idea it came from &rarr;</a></p>" % r["item_id"]
        b += "<div class=card>%s</div><form method=post action=/pipeline/%d/delete onsubmit=\"return confirm('Delete this card?')\"><button class=d>Delete</button></form>" % (pform(r, "/pipeline/%d" % i), i)
        return page("Edit card", b)

    @app.post("/pipeline/{i}")
    def psave(i: int, title: str = Form(...), site: str = Form(""), channel: str = Form("website"), stage: str = Form("planned"),
              due: str = Form(""), notes: str = Form(""), published_url: str = Form("")):
        with db() as c:
            c.execute("update pipeline set title=%s,site=%s,channel=%s,stage=%s,due=%s,notes=%s,published_url=%s,updated=now() where id=%s",
                      pvals(title, site, channel, stage, due, notes, published_url) + (i,))
        return RedirectResponse("/pipeline", 303)

    @app.post("/pipeline/{i}/move")
    def pmove(i: int, d: int = Form(...)):
        keys = [s for s, _ in STAGES]
        r = q("select stage from pipeline where id=%s", (i,))
        if r:
            n = max(0, min(2, (keys.index(r[0]["stage"]) if r[0]["stage"] in keys else 0) + (1 if d > 0 else -1)))
            with db() as c:
                c.execute("update pipeline set stage=%s, updated=now() where id=%s", (keys[n], i))
        return RedirectResponse("/pipeline", 303)

    @app.post("/pipeline/{i}/delete")
    def pdel(i: int):
        with db() as c:
            c.execute("delete from pipeline where id=%s", (i,))
        return RedirectResponse("/pipeline", 303)

    # ---------------- Trends and outliers ----------------
    def spark(vals, w=110, h=26):
        mx = max(vals) or 1
        step = w / max(1, len(vals) - 1)
        pts = " ".join("%.1f,%.1f" % (k * step, h - 2 - (v / mx) * (h - 4)) for k, v in enumerate(vals))
        return "<svg width=%d height=%d viewBox='0 0 %d %d'><polyline fill=none stroke='#6cf' stroke-width=2 points='%s'/></svg>" % (w, h, w, h, pts)

    @app.get("/trends")
    def trends(site: str = ""):
        rows = items("where d.discovered_at > now()-interval '56 days'", (), 5000)
        if site:
            rows = [r for r in rows if site in r["sites"]]
        now = datetime.now(TZ)
        first = min((r["discovered_at"] for r in rows), default=now)
        weeks = 8
        series = {}
        for r in rows:
            wk = int((now - r["discovered_at"]).days // 7)
            if wk < weeks:
                for s in r["seeds"]:
                    series.setdefault(s, [0] * weeks)[weeks - 1 - wk] += 1
        b = CSS + "<h1>&#128200; Trends and outliers</h1>"
        b += "<div class=pills>" + "".join("<a class='%s' href='/trends?%s'>%s</a>" % ("on" if site == v else "", qs(site=v), l)
                                         for v, l in [("", "All sites")] + [(s, s) for s in sites_load()]) + "</div>"
        b += "<h2 class=sec>Seed topics, items found per week</h2>"
        if (now - first).days < 14:
            b += "<p class=m>Rising and falling need two full weeks of data. The first comparison is on %s; until then this shows counts so far.</p>" % (
                (first + timedelta(days=14)).strftime("%b %d"))
        if series:
            ranked = sorted(series.items(), key=lambda kv: (kv[1][-1] - kv[1][-2], kv[1][-1]), reverse=True)
            b += "<div class=card><table class=k><tr><th>Topic</th><th>8 weeks</th><th>This wk</th><th>Last wk</th><th>Change</th></tr>"
            for s, v in ranked[:40]:
                ch = v[-1] - v[-2]
                b += "<tr><td>%s</td><td>%s</td><td>%d</td><td>%d</td><td class='%s'>%s</td></tr>" % (
                    e(s), spark(v), v[-1], v[-2], "up" if ch > 0 else "dn" if ch < 0 else "m", ("+%d" % ch) if ch > 0 else ch)
            b += "</table></div>"
        else:
            b += "<p class=m>No seed-topic matches yet.</p>"
        newt = q("select site,keyword,created_at from research.topics where created_at > now()-interval '7 days' and source is distinct from 'seed' order by created_at desc limit 40")
        newt = [r for r in newt if r["site"] != "_global" and (not site or r["site"] == site)]
        if newt:
            b += "<h2 class=sec>New topics found this week</h2><div class=card>" + "".join(
                "<span class=tag>%s</span>" % e(r["keyword"]) for r in newt) + "</div>"

        sug = q("select site,seed,phrase,first_seen,times_seen from research.yt_suggestions order by first_seen desc, times_seen desc limit 3000")
        sug = [r for r in sug if not site or r["site"] == site]
        if sug:
            oldest = min(r["first_seen"] for r in sug)
            fresh = [r for r in sug if r["first_seen"] > now - timedelta(days=7)] if (now - oldest).days >= 7 else []
            b += "<h2 class=sec>What people type into YouTube search</h2><div class=card>"
            if fresh:
                b += "<div class=m>New this week (%d)</div>" % len(fresh) + "".join("<span class=tag style='background:#1f3a2e'>%s</span>" % e(r["phrase"]) for r in fresh[:60])
            else:
                b += "<div class=m>New-this-week tracking starts %s. For now, the most common phrases:</div>" % (oldest + timedelta(days=7)).strftime("%b %d")
            top = sorted(sug, key=lambda r: -r["times_seen"])[:60]
            b += "<div style='margin-top:6px'>" + "".join("<span class=tag>%s</span>" % e(r["phrase"]) for r in top) + "</div>"
            b += "<div class=m>From YouTube's autocomplete for your seed topics. Good video titles and tags.</div></div>"
        rum = [r for r in rows if r["kind"] == "rumble"]
        wk = now - timedelta(days=7)
        rum = sorted([r for r in rum if r["discovered_at"] > wk or (r["raw"] or {}).get("week") == now.strftime("%G-W%V")],
                     key=lambda r: -int((r["raw"] or {}).get("views") or 0))
        if not site:
            rum = sorted(items("where d.kind='rumble' and d.discovered_at > now()-interval '8 days'", (), 300),
                         key=lambda r: -int((r["raw"] or {}).get("views") or 0))
        rum = [r for r in rum if not (r["raw"] or {}).get("live")]
        b += "<h2 class=sec>Top on Rumble this week</h2>"
        if rum:
            b += "<div class=card>" + "".join("<div style='margin:6px 0'><a href=/ideas/%d>%s</a>%s<div class=m>%s views &middot; %s</div></div>" % (
                r["id"], e((r["title"] or "")[:100]), " <span class=tag>%s</span>" % e(", ".join(r["sites"])) if r["sites"] else "",
                num((r["raw"] or {}).get("views")), e((r["raw"] or {}).get("channel") or "")) for r in rum[:15]) + "</div>"
            b += "<p class=m>Rumble's site-wide weekly top list (search is blocked to bots, so it can't be searched by topic). Tagged ones match your seed topics.</p>"
        else:
            b += "<div class=card><span class=m>Nothing yet. The daily job reads Rumble's weekly top list.</span></div>"

        # outliers: views per day against the median for the same seed search
        vids = [r for r in rows if r["kind"] == "youtube"]
        for r in vids:
            raw = r["raw"] or {}
            try:
                pub = datetime.fromisoformat(raw.get("published", "").replace("Z", "+00:00"))
                r["vpd"] = int(raw.get("views") or 0) / max(1, (now - pub).days)
                r["days"] = (now - pub).days
            except Exception:
                r["vpd"], r["days"] = 0, 0
        byseed = {}
        for r in vids:
            byseed.setdefault((r["raw"] or {}).get("seed", ""), []).append(r["vpd"])
        out = []
        for r in vids:
            peers = byseed.get((r["raw"] or {}).get("seed", ""), [])
            if len(peers) >= 3:
                med = statistics.median(peers) or 1
                r["ratio"] = r["vpd"] / med
                subs = int((r["raw"] or {}).get("subs") or 0)
                r["small"] = subs and subs < 100000 and int((r["raw"] or {}).get("views") or 0) > 3 * subs
                if r["ratio"] >= 2 or r["small"]:
                    out.append(r)
        out.sort(key=lambda r: (bool(r["small"]), r["ratio"]), reverse=True)
        b += "<h2 class=sec>Outlier videos</h2><p class=m>Videos pulling far more views per day than others on the same topic, or small channels with views over 3 times their subscribers. These angles are working right now.</p>"
        if out:
            b += "<div class=card>"
            for r in out[:15]:
                raw = r["raw"] or {}
                b += "<div style='margin:8px 0'><a href=/ideas/%d>%s</a><div class=m>%s &middot; %s views in %d days &middot; <b class=up>%.1f&times;</b> the usual for &ldquo;%s&rdquo;%s</div></div>" % (
                    r["id"], e((r["title"] or "")[:110]), e(raw.get("channel") or ""), num(raw.get("views")), r["days"], r["ratio"], e(raw.get("seed", "")),
                    (" &middot; small channel (%s subs)" % num(raw.get("subs"))) if r["small"] else "")
            b += "</div>"
        else:
            b += "<div class=card><span class=m>None yet. Outliers need 3 or more videos per topic; more arrive with each daily run.</span></div>"
        return page("Trends", b)

    # ---------------- Site health ----------------
    def serpbear(domain):
        try:
            try:
                con = sqlite3.connect("file:%s?mode=ro" % SERPBEAR_DB, uri=True, timeout=3)
                con.execute("select 1 from keyword limit 1")
            except sqlite3.OperationalError:
                con = sqlite3.connect("file:%s?immutable=1" % SERPBEAR_DB, uri=True, timeout=3)
            con.row_factory = sqlite3.Row
            rows = con.execute("select * from keyword where domain=? or domain like ?", (domain, "%" + domain)).fetchall()
            con.close()
            return [dict(r) for r in rows], None
        except Exception as ex:
            return [], str(ex)[:80]

    @app.get("/site-health")
    def site_health():
        sites = sites_load()
        b = CSS + "<h1>&#129658; Site health</h1>"
        allev = q("select watch_url,change_type,diff_summary,seen_at from research.change_events order by seen_at desc limit 200")
        used = set()
        for site in sites:
            if sites[site].get("type") == "channel":
                continue
            b += "<h2 class=sec>%s</h2>" % e(site)
            if site in NOTES:
                b += "<p class=m>%s</p>" % e(NOTES[site])
            run = q("select id,started_at,finished_at,site from research.audit_runs where site ilike %s order by started_at desc limit 1", ("%" + site + "%",))
            b += "<div class=card><b>Audit</b>"
            if run:
                run = run[0]
                fs = q("select issue,severity,count(*) n,min(url) url from research.audit_findings where run_id=%s group by 1,2 order by 3 desc", (run["id"],))
                tot = sum(x["n"] for x in fs)
                b += " <span class=m>%s &middot; %d issues</span>" % (age_txt(run["started_at"]), tot)
                if fs:
                    b += "<table class=k><tr><th>Issue</th><th>Level</th><th>Pages</th><th>Example</th></tr>" + "".join(
                        "<tr><td>%s</td><td>%s</td><td>%d</td><td><a href='%s' target=_blank rel=noopener>open</a></td></tr>" % (
                            e(x["issue"].replace("_", " ")), e(x["severity"] or ""), x["n"], e(x["url"] or "")) for x in fs) + "</table>"
                else:
                    b += "<p class=m>No problems found.</p>"
            else:
                b += "<p class=m>No audit yet. Turn on Site audit in <a href=/automations>Automations</a>, or run a full crawl in <a href='%s' target=_blank>SEOnaut</a>.</p>" % SEONAUT
            b += "</div>"
            ev = [x for x in allev if site in (x["watch_url"] or "")]
            used |= {id(x) for x in ev}
            b += "<div class=card><b>Page changes</b>"
            b += "".join("<div class=m>%s &middot; <a href='%s' target=_blank rel=noopener>%s</a> %s</div>" % (
                age_txt(x["seen_at"]), e(x["watch_url"]), e(x["watch_url"][:60]), e((x["diff_summary"] or "")[:80])) for x in ev[:8]) or \
                "<p class=m>No watched pages on this site. Add some in <a href='%s' target=_blank>Changedetection</a>.</p>" % CHANGEDET
            b += "</div>"
            kws, err = serpbear(site)
            b += "<div class=card><b>Google ranks</b>"
            if kws:
                b += "<table class=k><tr><th>Keyword</th><th>Position</th><th>Change</th></tr>"
                for k in sorted(kws, key=lambda k: (k.get("position") or 999)):
                    try:
                        hist = json.loads(k.get("history") or "{}")
                        vals = [v for _, v in sorted(hist.items())]
                        prev = vals[-2] if len(vals) > 1 else None
                    except Exception:
                        prev = None
                    pos = k.get("position") or 0
                    chg = (prev - pos) if prev and pos else 0
                    b += "<tr><td>%s</td><td>%s</td><td class='%s'>%s</td></tr>" % (
                        e(k.get("keyword", "")), pos or "&gt;100", "up" if chg > 0 else "dn" if chg < 0 else "m", ("+%d" % chg) if chg > 0 else (chg or ""))
                b += "</table>"
            else:
                b += "<p class=m>No keywords tracked for this site. Add the site and keywords in <a href='%s' target=_blank>SerpBear</a> (it needs the Serper key from <a href=/keys>Keys</a>).</p>" % SERPBEAR
            b += "</div>"
        other = [x for x in allev if id(x) not in used][:10]
        if other:
            b += "<h2 class=sec>Other watched pages</h2><div class=card>" + "".join(
                "<div class=m>%s &middot; <a href='%s' target=_blank rel=noopener>%s</a></div>" % (age_txt(x["seen_at"]), e(x["watch_url"]), e(x["watch_url"][:70])) for x in other) + "</div>"
        return page("Site health", b)

    # ---------------- Channels ----------------
    @app.get("/channels")
    def channels(site: str = ""):
        sites = sites_load()
        chs = q("select * from research.yt_channels order by role, subs desc nulls last")
        vids = q("select v.*, (select views from research.yt_video_snapshots s where s.video_id=v.video_id and s.day <= current_date-7 order by day desc limit 1) wk "
                 "from research.yt_channel_videos v order by published desc nulls last")
        byc = {}
        for v in vids:
            byc.setdefault(v["channel_id"], []).append(v)
        now = datetime.now(TZ)
        b = CSS + "<h1>&#128250; Channels</h1><p class=m>Your YouTube and Rumble channels and the competitors you list on each site's page in Settings, Sites. Updated by the daily research job.</p>"
        b += "<div class=pills>" + "".join("<a class='%s' href='/channels?%s'>%s</a>" % ("on" if site == v else "", qs(site=v), l)
                                         for v, l in [("", "All")] + [(s, s) for s in sites]) + "</div>"
        configured = [s for s, c in sites.items() if c.get("channel") or c.get("competitors") or c.get("rumble_channel")]
        if not configured:
            b += "<div class=card>No channels set yet. Add your channel and competitors under <a href=/sites>Settings, Sites</a>.</div>"
        for s in sites:
            if site and s != site:
                continue
            mine = [c for c in chs if c["site"] == s]
            if not mine:
                if s in configured:
                    b += "<h2 class=sec>%s</h2><p class=m>Set up, waiting for the next daily run.</p>" % e(s)
                continue
            b += "<h2 class=sec>%s</h2>" % e(s)
            for c in mine:
                vs = byc.get(c["channel_id"], [])
                vpd = []
                for v in vs:
                    days = max(1, (now - v["published"]).days) if v["published"] else 1
                    v["vpd"] = (v["views"] or 0) / days
                    v["days"] = days
                    vpd.append(v["vpd"])
                base = [v["vpd"] for v in vs if 7 <= v["days"] <= 90]   # uploads 1 week to 3 months old
                med = statistics.median(base) if len(base) >= 3 else 0
                rumble = c["channel_id"].startswith("rumble:")
                link = c["handle"] if rumble else "https://www.youtube.com/" + (c["handle"] or "")
                role = "Your channel" if c["role"] == "own" else "Competitor"
                b += "<div class=card><b><a href='%s' target=_blank rel=noopener>%s</a></b> <span class=tag>%s</span><span class=tag>%s</span>" % (
                    e(link), e(c["title"] or c["handle"] or ""), "Rumble" if rumble else "YouTube", role)
                b += "<div class=m>%s %s &middot; %s views &middot; %s videos &middot; checked %s</div>" % (
                    num(c["subs"]), "followers" if rumble else "subscribers", num(c["views"]), num(c["videos"]), age_txt(c["fetched_at"]))
                if vs:
                    b += "<table class=k><tr><th>Recent video</th><th>Views</th><th>Last 7 days</th><th>vs usual</th></tr>"
                    for v in vs[:10 if c["role"] == "own" else 6]:
                        url = ("https://rumble.com" + v["video_id"][7:]) if rumble else "https://www.youtube.com/watch?v=" + v["video_id"]
                        gain = ("+" + num((v["views"] or 0) - v["wk"])) if v["wk"] is not None else "&ndash;"
                        ratio = v["vpd"] / med if med and 7 <= v["days"] <= 90 else 0
                        hot = "up" if ratio >= 2 else "dn" if ratio and ratio < 0.5 else "m"
                        rtxt = ("%.1f&times;" % ratio) if ratio else ("new" if v["days"] < 7 else "")
                        b += "<tr><td><a href='%s' target=_blank rel=noopener>%s</a><div class=m>%s</div></td><td>%s</td><td>%s</td><td class='%s'>%s</td></tr>" % (
                            e(url), e((v["title"] or "")[:70]), "%d days ago" % v["days"], num(v["views"]), gain, hot,
                            rtxt)
                    b += "</table><div class=m>&ldquo;vs usual&rdquo; compares views per day with this channel's other uploads from the last 3 months; 2&times; or more is working. Uploads under a week old show &ldquo;new&rdquo;: watch their Last 7 days column instead.</div>"
                b += "</div>"
        return page("Channels", b)

    def counts():
        r = q("select (select count(*) from pipeline where stage<>'published') open, (select count(*) from pipeline where due < current_date and stage<>'published') overdue")
        return r[0] if r else {"open": 0, "overdue": 0}
    return counts
