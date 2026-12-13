"""Business setup: a profile per business (what it has) that generates its own setup checklist.

Profile lives in sites.json (same entry the research job reads). Manual ticks live in cc.setup_status.
Items that can be checked automatically tick themselves.
"""
import os, re, json, sqlite3
from html import escape as e
from fastapi import Form, Request
from fastapi.responses import RedirectResponse
from urllib.parse import quote
import mflux
import serpbear

SCHEMA = """create table if not exists setup_status(site text not null, item text not null, status text not null, updated timestamptz default now(), primary key(site,item));
create table if not exists competitor_dismissed(site text, kind text, ident text, primary key(site,kind,ident));"""
CATEGORIES = [("", "Pick one"), ("realestate", "Real estate"), ("coaching", "Coaching, therapy and wellness"), ("health", "Health and medical"),
              ("retail", "Retail or online store"), ("food", "Restaurant or food"), ("homeservices", "Home services (trades, cleaning, repair)"),
              ("professional", "Professional services (legal, finance, consulting)"), ("creator", "Creator, media or education"),
              ("faith", "Faith or nonprofit"), ("other", "Other")]
LOCAL_CATS = {"realestate", "food", "homeservices", "health"}
GOALS = [("leads", "More leads, calls or inquiries"), ("traffic", "More website visitors"), ("youtube", "More YouTube views and subscribers"),
         ("rumble", "More Rumble views and followers"), ("social", "More Facebook reach and shares"), ("email", "Grow the email list"),
         ("clients", "More clients, members or sales"), ("brand", "Be known as the expert on my topics")]
PLATFORMS = [("wordpress", "WordPress"), ("boldtrail", "BoldTrail / kvCORE"), ("wix", "Wix"), ("squarespace", "Squarespace"),
             ("shopify", "Shopify"), ("other", "Other"), ("none", "No website")]
NEWS = [("", "None"), ("mailchimp", "Mailchimp"), ("boldtrail", "BoldTrail / kvCORE email"), ("substack", "Substack"), ("other", "Other")]
UMAMI = "https://hal9000-admin.YOUR-TAILNET.ts.net:3012"
SEARCH_CONSOLE = "https://search.google.com/search-console"
CSS = """<style>
.prog{height:10px;background:#333;border-radius:5px;overflow:hidden;margin:6px 0}.prog span{display:block;height:100%;background:#2a6}
.ci{display:flex;gap:10px;align-items:flex-start;padding:8px 0;border-bottom:1px solid #262626}.ci .ic{font-size:20px;width:26px;flex:none;text-align:center}
.ci details{margin-top:4px}.ci summary{cursor:pointer;color:#9cf;font-size:13px}.ci ol{margin:6px 0 0 18px;padding:0;font-size:14px}
.ci .who{font-size:11px;padding:1px 6px;border-radius:8px;background:#2c3442;margin-left:6px}.ci .acts{display:flex;gap:6px;margin-top:6px}
.ci .acts form{margin:0}.ci>div{min-width:0}.ci .url{overflow-wrap:anywhere;word-break:break-all}.ci>form{flex:none}.ci>form button{width:auto;margin:0;padding:5px 10px;font-size:13px}
table.k td{overflow-wrap:anywhere}.card{overflow-wrap:anywhere}
.ci .acts form{margin:0}.ci .acts button{padding:5px 10px;font-size:13px;width:auto;margin:0}
h2.sec{margin:20px 0 6px;font-size:16px;color:#9cf;text-transform:uppercase;letter-spacing:.06em}
table.k{width:100%;border-collapse:collapse;font-size:14px;margin-top:6px}table.k td,table.k th{padding:5px 4px;border-bottom:1px solid #2a2a2a;text-align:left}table.k th{color:#999;font-weight:500}
table.k form button{padding:3px 8px;font-size:12px;width:auto;margin:0}
.chk label{display:flex;gap:8px;align-items:center;margin:6px 0}.chk input[type=checkbox]{width:auto}
</style>"""


def steps_gsc(p):
    pl = p.get("platform")
    if pl == "wordpress":
        return ["Open Search Console and add a URL-prefix property for the site.",
                "Easiest: in WordPress install the free <b>Site Kit by Google</b> plugin and sign in; it verifies the site for you.",
                "Or copy the HTML-tag code and paste it in Yoast or Rank Math under Webmaster Tools.",
                "Tell Claude when it's verified so the data pull can be set up."]
    if pl == "boldtrail":
        return ["Open Search Console and add a <b>Domain</b> property for the site.",
                "Verify with the DNS TXT record: add it where the domain is registered (GoDaddy, Google Domains/Squarespace, etc.).",
                "If you can't reach the DNS, ask BoldTrail support to add Google's verification tag to the site header.",
                "Tell Claude when it's verified."]
    return ["Open Search Console and add a Domain property.", "Verify with the DNS TXT record at your domain registrar.", "Tell Claude when it's verified."]


def steps_umami(p):
    base = ["Claude first makes Umami reachable from the internet (item above).",
            "Open Umami, Settings, Websites, Add website, and enter the site's address.",
            "Open the new website's Tracking code and copy it."]
    pl = p.get("platform")
    if pl == "wordpress":
        return base + ["In WordPress install the free <b>WPCode</b> plugin, add a Header snippet, paste the code, and save."]
    if pl == "boldtrail":
        return base + ["In BoldTrail's website settings look for a custom code or header scripts box and paste it there.",
                       "If there's no such box, ask BoldTrail support whether they allow custom tracking scripts."]
    if pl in ("wix", "squarespace", "shopify"):
        return base + ["Paste it in the site's custom code / code injection setting for the header (all pages)."]
    return base + ["Paste it into the site's header on every page."]


def items(p, ctx):
    """(key, section, title, who, why, steps, link, auto) — auto: True/False when it can be checked, None when manual."""
    site, has_web = p["_name"], p.get("platform") not in (None, "", "none")
    L = []
    if has_web:
        L += [
            ("gsc", "Website", "Verify the site in Google Search Console", "you", "Shows which Google searches find the site, clicks and positions. The most valuable free SEO data.", steps_gsc(p), SEARCH_CONSOLE, ctx.get("gsc_prop")),
            ("gsc_link", "Website", "Sign in with Google in the Command Center", "you", "So the daily job pulls your search data and suggests page fixes. One sign-in covers every business.",
             ["Open the Google page (link below) and tap Sign in with Google.", "Use the Google account that sees this site in Search Console.",
              "If Google warns the app isn't verified, tap Advanced, then Go to SEO Command Center. It's your own app."], "/google", ctx.get("gsc_link")),
            ("bing", "Website", "Add the site to Bing Webmaster Tools", "you", "Free backlink and search data; Bing also feeds ChatGPT and Copilot search.",
             ["Sign in at Bing Webmaster Tools with a Microsoft account.", "Choose Import from Google Search Console; it copies the site over."], "https://www.bing.com/webmasters", None),
            ("umami_public", "Website", "Make Umami reachable from the internet", "claude", "Visitors' browsers must reach Umami for the tracking code to count them.",
             ["Claude adds a Tailscale Funnel address for Umami (same way as the connector)."], None, ctx.get("umami_public")),
            ("umami", "Website", "Add the Umami tracking code to the site", "you", "Counts visitors, top pages and where visitors come from, without cookies.", steps_umami(p), UMAMI, None),
            ("serpbear", "Website", "Track 10 key searches in SerpBear", "you", "Daily Google position for the searches that matter most.",
             ["Save the Serper key in Keys first (shared item at the top).", "Open SerpBear, add the domain, then add 10 keywords. Your seed topics are a good start."],
             "https://hal9000-admin.YOUR-TAILNET.ts.net:3013", ctx.get("serpbear")),
        ]
        if p.get("platform") == "boldtrail":
            L.append(("audit", "Website", "Site audit", "you", "BoldTrail blocks the server's crawler, so audits run from your browser instead.",
                      ["In Chrome, open the site with the Detailed SEO and SEOquake extensions and check each main page.",
                       "Search Console's Pages and Core Web Vitals reports cover the rest once verified."], None, None))
        else:
            L.append(("audit", "Website", "Weekly site audit", "claude", "Finds missing titles, descriptions, headings and broken pages.",
                      ["Turn on Site audit in Automations with this site's address."], "/automations", ctx.get("audit")))
            L.append(("sitemap", "Website", "Submit the sitemap in Search Console", "you", "Helps Google find every page.",
                     ["WordPress: Yoast or Rank Math makes /sitemap_index.xml.", "In Search Console open Sitemaps and submit it."] if p.get("platform") == "wordpress"
                     else ["Find the sitemap address (often /sitemap.xml).", "In Search Console open Sitemaps and submit it."], SEARCH_CONSOLE, None))
    if p.get("local") or p.get("category") in LOCAL_CATS:
        L.append(("gbp", "Website", "Claim the Google Business Profile", "you", "For a local business it often brings more calls than the website. Post on it weekly.",
                  ["Open Google Business Profile and claim or create the business.", "Verify it (video or postcard), add photos, hours, service area.",
                   "Post weekly; the Pipeline can hold those posts as Other social."], "https://business.google.com", None))
    L += [("about", "Research", "Describe the business and its goals", "you", "Claude uses this to judge which ideas fit and what to suggest.",
           ["Fill in About the business at the top of this page: category, description, area, customers and goals."], None, ctx.get("about")),
          ("web_comp", "Research", "List 3 or more competitor websites", "you", "Used to compare topics and watch their pages for changes.",
           ["Add them in the Competitors box above, or tap Add on the suggestions."], None, ctx.get("web_comp")),
          ("seeds", "Research", "At least 5 seed topics", "you", "Seeds drive every search the daily job makes.",
           ["Open Settings, Sites, Edit, and list the topics the business wants to be known for."], "/sites/edit?name=" + site, ctx.get("seeds"))]
    if p.get("channel"):
        L += [
            ("yt_data", "YouTube", "Channel stats coming in", "claude", "Public stats for every video, used by the Growth page.", ["Happens in the daily job."], "/growth?site=" + site, ctx.get("yt_data")),
            ("yt_comp", "YouTube", "Add 3 to 5 competitor channels", "you", "Shows what's working for similar channels.",
             ["Use the form above: one @handle per line."], None, ctx.get("yt_comp")),
            ("yt_analytics", "YouTube", "Connect YouTube Analytics", "claude", "Watch time, click-through rate, traffic sources and audience retention. The best data for growing views.",
             ["Claude builds the Google sign-in connection; you sign in once with the channel's Google account.", "Needs the Google Cloud project that holds the YouTube key."], None, None),
            ("yt_ext", "YouTube", "Sign in to vidIQ and TubeBuddy", "you", "Keyword scores and tag ideas inside YouTube.",
             ["Open the server Chrome (noVNC) and sign in to both extensions yourself."], None, None),
        ]
    if p.get("rumble_channel"):
        L.append(("rumble", "Rumble", "Rumble channel stats coming in", "claude", "Video views and followers, used by Growth.", ["Happens in the daily job."], "/growth?site=" + site, ctx.get("rumble")))
    if p.get("facebook"):
        L.append(("fb", "Facebook", "Check Facebook Page insights weekly", "you", "Facebook has no free data feed without an approved app, so this one stays manual.",
                  ["Open Meta Business Suite, Insights.", "Note the top 3 posts each week in Notes, so Claude can use them."], "https://business.facebook.com/latest/insights", None))
    if p.get("newsletter"):
        L.append(("nl", "Newsletter", "Share newsletter results monthly", "you", "Open and click rates show which subjects land.",
                  ["Copy the last month's open and click rates per issue into Notes."], "/notes", None))
    return L


GOAL_ITEMS = {"leads": {"gsc", "gbp", "umami", "about"}, "traffic": {"gsc", "gsc_link", "sitemap", "serpbear", "umami", "audit", "bing", "web_comp"},
              "youtube": {"yt_data", "yt_comp", "yt_analytics", "yt_ext"}, "rumble": {"rumble"}, "social": {"fb"}, "email": {"nl"},
              "clients": {"gsc", "umami", "gbp", "about"}, "brand": {"seeds", "web_comp", "yt_comp", "about"}}
USED = {"category": "Picks local-business items (like Google Business Profile) and guides Claude's suggestions.",
        "description": "Read by Claude when it writes suggestions (the connector, being built next).",
        "area": "Local businesses: YouTube search phrases are also checked with your area. Also read by Claude.",
        "audience": "Read by Claude when it writes suggestions (the connector, being built next).",
        "goals": "Setup items that serve your goals are tagged and listed first. Claude also aims its suggestions at them.",
        "notes": "Read by Claude when it writes suggestions (the connector, being built next).",
        "platform": "Writes the setup steps for your website builder.",
        "channel": "Daily channel stats: Channels and Growth pages.",
        "competitors": "Daily stats for Growth (you vs them); their new uploads appear in Ideas.",
        "competitor_sites": "New pages they publish appear in Ideas each day.",
        "rumble_channel": "Daily Rumble stats: Channels and Growth pages.",
        "facebook": "Only adds the weekly Facebook insights item below; Facebook has no free data feed.",
        "newsletter": "Only adds the monthly newsletter results item below; there's no data feed yet."}


def register(app, page, db, sites_load, sites_save, keytitles):
    with db() as c:
        c.execute(SCHEMA)

    def q(sql, args=()):
        try:
            with db() as c:
                return c.execute(sql, args).fetchall()
        except Exception:
            return []

    def ctx_for(site, p):
        ctx = {}
        ch = q("select channel_id, role from research.yt_channels where site=%s", (site,))
        ctx["yt_data"] = any(r["role"] == "own" and not r["channel_id"].startswith("rumble:") for r in ch) if p.get("channel") else None
        ctx["rumble"] = any(r["channel_id"].startswith("rumble:") for r in ch) if p.get("rumble_channel") else None
        ctx["yt_comp"] = len(p.get("competitors", [])) >= 3
        ctx["web_comp"] = len(p.get("competitor_sites", [])) >= 3
        ctx["about"] = bool(p.get("category") and len(p.get("description", "")) >= 30 and p.get("goals"))
        ctx["seeds"] = len(p.get("seeds", [])) >= 5
        ctx["gsc_link"] = bool(q("select 1 from secrets where name='Google sign-in (token)' and secret_enc<>''"))
        ctx["gsc_prop"] = True if q("select 1 from research.gsc_daily where site=%s limit 1", (site,)) else None
        ctx["audit"] = bool(q("select 1 from research.audit_runs where site ilike %s limit 1", ("%" + site + "%",)))
        ctx["umami_public"] = bool(q("select 1 from settings where key='umami_public_url' and value<>''"))
        try:
            con = sqlite3.connect("file:/data/serpbear/database.sqlite?immutable=1", uri=True, timeout=3)
            ctx["serpbear"] = con.execute("select count(*) from keyword where domain like ?", ("%" + site,)).fetchone()[0] >= 5
            con.close()
        except Exception:
            ctx["serpbear"] = False
        return ctx

    def shared():
        saved = {r["name"] for r in q("select name from secrets where secret_enc<>''")}
        try:
            yt = os.path.getsize("/data/youtube-api-key.txt") > 5
        except Exception:
            yt = False
        return [("YouTube Data API key", yt or "YouTube Data API key" in saved),
                ("Serper API key (for SerpBear)", "Serper API key (for SerpBear)" in saved)]

    def status_map(site):
        return {r["item"]: r["status"] for r in q("select item,status from setup_status where site=%s", (site,))}

    def checklist(site, p):
        p = dict(p, _name=site)
        ctx, st = ctx_for(site, p), status_map(site)
        mine = set().union(*[GOAL_ITEMS.get(g, set()) for g in p.get("goals", [])]) if p.get("goals") else set()
        rows = sorted(items(p, ctx), key=lambda r: (["Research", "Website", "YouTube", "Rumble", "Facebook", "Newsletter"].index(r[1]), r[0] not in mine))
        rows = [r + (r[0] in mine,) for r in rows]
        done = 0
        for r in rows:
            auto = r[7]
            if auto is True or st.get(r[0]) in ("done", "skip"):
                done += 1
        return rows, st, done

    @app.get("/business")
    def setup_home():
        sites = sites_load()
        b = CSS + "<h1>&#129517; Business setup</h1><p class=m>One profile per business. Tick what it has and you get its own setup list: which keys to get, where to sign in, what code goes on the site. Items the server can check tick themselves.</p>"
        b += "<h2 class=sec>Shared by all businesses</h2><div class=card>" + "".join(
            "<div>%s %s</div>" % ("&#9989;" if ok else "&#11036;", e(n)) for n, ok in shared()) + "<p><a href=/keys>Open Keys &rarr;</a></p></div>"
        for s, p in sites.items():
            rows, st, done = checklist(s, p)
            pct = int(100 * done / len(rows)) if rows else 0
            has = [x for x, ok in (("website", p.get("platform") not in (None, "", "none")), ("YouTube", p.get("channel")), ("Rumble", p.get("rumble_channel")),
                                    ("Facebook", p.get("facebook")), ("newsletter", p.get("newsletter"))) if ok]
            b += "<a class=card style='display:block;text-decoration:none;color:inherit' href='/business/%s'><b>%s</b> <span class=m>%s</span><div class=prog><span style='width:%d%%'></span></div><div class=m>%d of %d done &middot; %s</div></a>" % (
                e(s), e(p.get("business") or s), e(s), pct, done, len(rows), e(", ".join(has)) or "profile not filled in yet")
        b += "<div class=card><b>Add a business</b><form method=post action=/sites/add><input name=name placeholder='website address (example.com) or a name for a channel-only business' required><button>Add</button></form></div>"
        return page("Business setup", b)

    @app.get("/business/{site}")
    def setup_site(site: str, request: Request):
        sites = sites_load()
        if site not in sites:
            return RedirectResponse("/business", 303)
        p = sites[site]
        rows, st, done = checklist(site, p)
        opt = lambda v, cur, l: "<option value='%s'%s>%s</option>" % (v, " selected" if v == (cur or "") else "", l)
        chk = lambda n, l, on: "<label><input type=checkbox name=%s value=1%s> %s</label>" % (n, " checked" if on else "", l)
        b = CSS + "<p><a href=/business>&larr; Business setup</a></p><h1>%s</h1>" % e(p.get("business") or site)
        b += "<div class=card><b>Profile</b><form method=post action='/business/%s' class=chk>" % e(site)
        b += "<label class=m>Business name</label><input name=business value='%s'>" % e(p.get("business", ""))
        b += "<label class=m>Category</label><select name=category>%s</select>" % "".join(opt(v, p.get("category"), l) for v, l in CATEGORIES)
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["category"]
        b += "<label class=m>What the business does and who it serves (a few sentences)</label><textarea name=description rows=4>%s</textarea>" % e(p.get("description", ""))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["description"]
        b += "<label class=m>Service area (city, region, online, or worldwide)</label><input name=area value='%s'>" % e(p.get("area", ""))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["area"]
        b += "<label class=m>Ideal customers (who you want to reach)</label><input name=audience value='%s'>" % e(p.get("audience", ""))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["audience"]
        b += "<label class=m>Goals</label>" + "".join(chk("goal_" + k, l, k in p.get("goals", [])) for k, l in GOALS)
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["goals"]
        b += "<label class=m>Anything else Claude should know (offers, what makes you different, topics to avoid)</label><textarea name=notes rows=3>%s</textarea>" % e(p.get("profile_notes", ""))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["notes"]
        b += "<label class=m>Website platform</label><select name=platform>%s</select>" % "".join(opt(v, p.get("platform") or ("none" if p.get("type") == "channel" else ""), l) for v, l in [("", "Pick one")] + PLATFORMS)
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["platform"]
        b += chk("local", "Local business (serves a local area, like a realtor or shop)", p.get("local"))
        b += "<label class=m>YouTube channel (@handle)</label><input name=channel value='%s'>" % e(p.get("channel", ""))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["channel"]
        b += "<label class=m>Competitor websites (one per line)</label><textarea name=competitor_sites rows=3>%s</textarea>" % e("\n".join(p.get("competitor_sites", [])))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["competitor_sites"]
        b += "<label class=m>Competitor YouTube channels (one @handle or channel link per line)</label><textarea name=competitors rows=3>%s</textarea>" % e("\n".join(
            p.get("competitor_names", {}).get(x, x) + ("  [" + x + "]" if x in p.get("competitor_names", {}) else "") for x in p.get("competitors", [])))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["competitors"]
        b += "<label class=m>Rumble channel link</label><input name=rumble_channel value='%s'>" % e(p.get("rumble_channel", ""))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["rumble_channel"]
        b += "<label class=m>Facebook Page link</label><input name=facebook value='%s'>" % e(p.get("facebook", ""))
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["facebook"]
        b += "<label class=m>Newsletter tool</label><select name=newsletter>%s</select>" % "".join(opt(v, p.get("newsletter"), l) for v, l in NEWS)
        b += "<div class=m style='font-size:11px;margin:-2px 0 6px'>&#8627; %s</div>" % USED["newsletter"]
        b += "<button>Save profile</button></form><p class=m>Seed topics, goal and tags are on <a href='/sites/edit?name=%s'>the Sites page</a>.</p></div>" % e(site)
        b += suggestions_html(site, p)
        b += feeds_html(site, p, request.query_params.get("fmsg", ""))
        b += gsc_html(site, p)
        b += ranks_html(site, p, request.query_params.get("rmsg", ""))
        pct = int(100 * done / len(rows)) if rows else 0
        b += "<h2 class=sec>Setup list &middot; %d of %d done</h2><div class=prog><span style='width:%d%%'></span></div>" % (done, len(rows), pct)
        if not p.get("platform") and p.get("type") != "channel":
            b += "<p class=m>Pick the website platform above to get steps written for it.</p>"
        sec = None
        for key, section, title, who, why, steps, link, auto, forgoal in rows:
            if section != sec:
                b += "%s<div class=card><b>%s</b>" % ("</div>" if sec else "", e(section))
                sec = section
            s = "done" if auto is True else st.get(key, "")
            icon = {"done": "&#9989;", "skip": "&#10134;"}.get(s, "&#11036;")
            b += "<div class=ci><span class=ic>%s</span><div style='flex:1'><b>%s</b><span class=who>%s</span>%s<div class=m>%s</div>" % (
                icon, e(title), "Claude does this" if who == "claude" else "You",
                "<span class=who style='background:#1f3a2e'>for your goals</span>" if forgoal else "", e(why))
            b += "<details><summary>How</summary><ol>%s</ol></details>" % "".join("<li>%s</li>" % x for x in steps)
            acts = ""
            if link:
                acts += "<a href='%s' %s style='align-self:center'>Open &rarr;</a>" % (e(link), "target=_blank rel=noopener" if link.startswith("http") else "")
            if auto is None:
                for v, l in (("done", "Done"), ("skip", "Skip")) if not s else (("clear", "Undo"),):
                    acts += "<form method=post action='/business/%s/item'><input type=hidden name=item value='%s'><input type=hidden name=status value='%s'><button class=s>%s</button></form>" % (
                        e(site), key, v, l)
            else:
                acts += "<span class=m style='align-self:center'>%s</span>" % ("checked automatically" if auto else "ticks itself when found")
            b += "<div class=acts>%s</div></div></div>" % acts
        if sec:
            b += "</div>"
        return page("Business setup", b)

    @app.post("/business/{site}")
    async def setup_save(site: str, request: Request):
        f = await request.form()
        g = lambda k: (f.get(k) or "").strip()
        business, platform, local, channel, competitors = g("business"), g("platform"), g("local"), g("channel"), f.get("competitors") or ""
        rumble_channel, facebook, newsletter = g("rumble_channel"), g("facebook"), g("newsletter")
        d = sites_load()
        if site in d:
            p = d[site]
            fix = lambda h: h if h.startswith("@") or (h.startswith("UC") and len(h) == 24) else "@" + h
            ch = channel.strip().rstrip("/").split("/")[-1]
            comp = []
            for x in competitors.replace("\r", "").split("\n"):
                x = x.strip()
                if not x:
                    continue
                m = re.search(r"\[([^\]]+)\]\s*$", x)          # "Name  [UC...]" lines keep their id
                comp.append(m.group(1) if m else fix(x.rstrip("/").split("/")[-1]))
            sites_comp = []
            for x in (f.get("competitor_sites") or "").replace("\r", "").split("\n"):
                x = x.strip().lower()
                if x:
                    x = re.sub(r"^https?://", "", x).split("/")[0]
                    sites_comp.append(x[4:] if x.startswith("www.") else x)
            vals = {"business": business.strip(), "platform": platform if platform in dict(PLATFORMS) else "",
                    "local": bool(local), "channel": fix(ch) if ch else "", "competitors": comp,
                    "rumble_channel": rumble_channel.strip().split("?")[0].rstrip("/") if rumble_channel.strip().startswith("https://rumble.com/") else "",
                    "facebook": facebook.strip() if facebook.strip().startswith("https://") else "",
                    "newsletter": newsletter if newsletter in dict(NEWS) else "",
                    "category": g("category") if g("category") in dict(CATEGORIES) else "", "description": g("description")[:2000],
                    "area": g("area")[:200], "audience": g("audience")[:300], "goals": [k for k, _ in GOALS if f.get("goal_" + k)],
                    "profile_notes": g("notes")[:2000], "competitor_sites": list(dict.fromkeys(sites_comp))}
            names = {k: v for k, v in p.get("competitor_names", {}).items() if k in comp}
            if names:
                p["competitor_names"] = names
            else:
                p.pop("competitor_names", None)
            for k, v in vals.items():
                if v:
                    p[k] = v
                else:
                    p.pop(k, None)
            if vals["platform"] == "none":
                p["type"] = "channel"
            elif vals["platform"]:
                p.pop("type", None)
            sites_save(d)
        return RedirectResponse("/business/" + site, 303)

    def suggestions_html(site, p):
        dis = {(r["kind"], r["ident"]) for r in q("select kind,ident from competitor_dismissed where site=%s", (site,))}
        have = set(p.get("competitors", [])) | set(p.get("competitor_sites", []))
        rows = [r for r in q("select * from research.competitor_candidates where site=%s order by kind, hits desc, views desc", (site,))
                if (r["kind"], r["ident"]) not in dis and r["ident"] not in have]
        job = q("select id from automations where key='competitors'")
        b = "<div class=card><b>Suggested competitors</b> <span class=m>who keeps showing up for your topics</span>"
        if job:
            b += "<form method=post action=/automations/%d/run style='margin:6px 0'><button class=s>Find more now</button></form>" % job[0]["id"]
        if not rows:
            b += "<p class=m>No suggestions yet. Tap Find more now; results show here in a few minutes.</p>"
        for kind, label in (("website", "Websites"), ("youtube", "YouTube channels")):
            rs = [r for r in rows if r["kind"] == kind][:10]
            if not rs:
                continue
            b += "<div class=m style='margin-top:8px'>%s</div>" % label
            for r in rs:
                link = ("https://" + r["ident"]) if kind == "website" else "https://www.youtube.com/channel/" + r["ident"]
                why = ("in results for %d of your topics: %s" % (r["hits"], r["evidence"])) if kind == "website" else (
                    "%d videos in your topic results, %s views" % (r["hits"], format(int(r["views"] or 0), ",")))
                b += ("<div class=ci><div style='flex:1'><a href='%s' target=_blank rel=noopener><b>%s</b></a><div class=m>%s</div><div class=acts>"
                      "<form method=post action='/business/%s/comp'><input type=hidden name=kind value=%s><input type=hidden name=ident value='%s'><input type=hidden name=title value='%s'><input type=hidden name=act value=add><button>Add</button></form>"
                      "<form method=post action='/business/%s/comp'><input type=hidden name=kind value=%s><input type=hidden name=ident value='%s'><input type=hidden name=title value=''><input type=hidden name=act value=no><button class=s>No thanks</button></form>"
                      "</div></div></div>") % (e(link), e(r["title"] or r["ident"]), e(why), e(site), kind, e(r["ident"]), e(r["title"] or ""), e(site), kind, e(r["ident"]))
        return b + "</div>"

    def mf():
        import app as A
        t = mflux.token(db, A.FER)
        return mflux.MF(t) if t else None

    def feeds_html(site, p, msg):
        b = "<div class=card id=feeds><b>News feeds</b> <span class=m>new articles go to Ideas each day; you can also read them in <a href='https://hal9000-admin.YOUR-TAILNET.ts.net:3014' target=_blank rel=noopener>Miniflux</a></span>"
        if msg:
            b += "<div class=sg>%s</div>" % e(msg)
        m = mf()
        if not m:
            return b + "<p class=m>Save the Miniflux API key in <a href=/keys>Keys</a> first.</p></div>"
        try:
            have = m.feeds(site)
        except Exception as ex:
            return b + "<p class=m>Miniflux didn't answer (%s).</p></div>" % e(str(ex)[:60])
        for f in have:
            err = " &middot; <span style='color:#f66'>can't read it: %s</span>" % e(f.get("parsing_error_message", "")[:60]) if f.get("parsing_error_count") else ""
            b += ("<div class=ci><div style='flex:1'><b>%s</b><div class='m url'>%s%s</div></div><form method=post action='/business/%s/feeds/remove' style='margin:0'>"
                  "<input type=hidden name=feed_id value=%d><button class=s>Remove</button></form></div>") % (
                e(f["title"]), e(f["feed_url"][:80]), err, e(site), f["id"])
        urls = {f["feed_url"] for f in have}
        sug = [(sd, mflux.news_url(sd)) for sd in p.get("seeds", [])[:12] if mflux.news_url(sd) not in urls]
        b += "<form method=post action='/business/%s/feeds/add' class=chk>" % e(site)
        if sug:
            b += "<div class=m style='margin-top:8px'>Suggested: Google News for your topics (last 7 days)</div>"
            b += "".join("<label><input type=checkbox name=u value='%s'%s> %s</label>" % (e(u), " checked" if not have and i < 5 else "", e(sd)) for i, (sd, u) in enumerate(sug))
        b += "<label class=m>Or add any website, blog, YouTube channel or RSS link</label><input name=custom placeholder='https://...'>"
        b += "<button>Add feeds</button></form></div>"
        return b

    def sb():
        import app as A
        try:
            return serpbear.SB(db, A.FER)
        except Exception:
            return None

    def gsc_html(site, p):
        if "." not in site or p.get("platform") == "none" or p.get("type") == "channel":
            return ""
        b = "<div class=card id=gsc><b>Google Search Console</b> <span class=m>last 28 days, updated daily</span>"
        if not q("select 1 from secrets where name='Google sign-in (token)' and secret_enc<>''"):
            return b + "<p class=m>Not connected. <a href=/google>Sign in with Google</a> once to see which searches find this site.</p></div>"
        days = q("select day, clicks, impressions, position from research.gsc_daily where site=%s and day > (select max(day) from research.gsc_daily where site=%s) - 28 order by day", (site, site))
        if not days:
            return b + ("<p class=m>No data yet. It arrives with the next daily research run, if this Google account sees %s in "
                        "Search Console (check on the <a href=/google>Google page</a>).</p></div>") % e(site)
        cl, im = sum(d["clicks"] for d in days), sum(d["impressions"] for d in days)
        pos = sum(d["position"] * d["impressions"] for d in days) / im if im else 0
        b += "<div class=m style='margin:6px 0'><b>%s</b> clicks &middot; <b>%s</b> times shown &middot; average position <b>%.1f</b></div>" % (format(cl, ","), format(im, ","), pos)
        rows = q("select query, clicks c, impressions i, position p from research.gsc_query_totals where site=%s order by impressions desc limit 10", (site,))
        if rows:
            b += "<table class=k><tr><th>Top searches</th><th>Shown</th><th>Clicks</th><th>Pos</th></tr>" + "".join(
                "<tr><td>%s</td><td>%s</td><td>%s</td><td>%.0f</td></tr>" % (e(r["query"]), r["i"], r["c"], r["p"]) for r in rows) + "</table>"
        near = q("select count(*) n from research.discovery_items where kind='gsc' and raw->>'site'=%s", (site,))
        if near and near[0]["n"]:
            b += "<p><a href='/ideas?kind=gsc'>%d searches are close to page 1 &rarr; see them in Ideas</a></p>" % near[0]["n"]
        return b + "</div>"

    def ranks_html(site, p, msg):
        b = ("<div class=card id=ranks><b>Google rankings</b> <span class=m>checked daily by "
             "<a href='https://hal9000-admin.YOUR-TAILNET.ts.net:3013' target=_blank rel=noopener>SerpBear</a>; "
             "each search uses 1 Serper credit a day and sees page 1 (top 10)</span>")
        if msg:
            b += "<div class=sg>%s</div>" % e(msg)
        if "." not in site or p.get("platform") == "none" or p.get("type") == "channel":
            return b + "<p class=m>Only for businesses with a website.</p></div>"
        s = sb()
        if not s:
            return b + "<p class=m>Save the SerpBear login and the Serper key in <a href=/keys>Keys</a> first.</p></div>"
        try:
            if site not in s.domains():
                return b + ("<p class=m>%s isn't in SerpBear yet.</p><form method=post action='/business/%s/ranks/domain'>"
                            "<button>Start tracking %s</button></form></div>") % (e(site), e(site), e(site))
            kws = s.keywords(site)
        except Exception as ex:
            return b + "<p class=m>SerpBear didn't answer (%s).</p></div>" % e(str(ex)[:60])
        import app as A
        cr = serpbear.serper_credits(db, A.FER)
        total = 0
        try:
            total = sum(len(s.keywords(d)) for d in s.domains())
        except Exception:
            pass
        if cr is not None:
            days = int(cr / total) if total else 0
            b += "<div class=m>Serper credits left: <b>%s</b> &middot; %d searches tracked across all businesses &middot; lasts about %s</div>" % (
                format(cr, ","), total, ("%d days" % days) if total else "&ndash;")
        b += "<table class=k><tr><th>Search</th><th>Position</th><th></th></tr>"
        for k in sorted(kws, key=lambda x: (x.get("position") or 999, x["keyword"])):
            pos = k.get("position") or 0
            ps = "checking&hellip;" if k.get("updating") else ("<b>#%d</b>" % pos if pos else "<span class=m>not on page 1</span>")
            b += ("<tr><td>%s%s</td><td>%s</td><td><form method=post action='/business/%s/ranks/remove' style='margin:0'>"
                  "<input type=hidden name=id value=%d><button class=s>Remove</button></form></td></tr>") % (
                e(k["keyword"]), (" <span class=m>(%s)</span>" % e(k["city"])) if k.get("city") else "", ps, e(site), int(k["ID"]))
        b += "</table>"
        have = {k["keyword"].lower() for k in kws}
        sug = [x for x in p.get("seeds", []) if x.lower() not in have][:12]
        cities = [k.get("city") for k in kws if k.get("city")]
        area = cities[0] if cities else (p.get("area", "") if (p.get("local") or p.get("category") in LOCAL_CATS) and
                                          p.get("area", "").lower() not in ("online", "worldwide") else "")
        b += "<form method=post action='/business/%s/ranks/add' class=chk>" % e(site)
        if sug:
            b += "<div class=m style='margin-top:8px'>Suggested from your topics</div>" + "".join(
                "<label><input type=checkbox name=k value='%s'> %s</label>" % (e(x), e(x)) for x in sug)
        b += "<label class=m>Or type searches, one per line</label><textarea name=more rows=3 placeholder='queen creek homes for sale'></textarea>"
        b += "<label class=m>Local area for these searches (blank = whole US)</label><input name=city value='%s' placeholder='San Tan Valley, Arizona'>" % e(area)
        b += "<button>Track these</button></form></div>"
        return b

    @app.post("/business/{site}/ranks/domain")
    def ranks_domain(site: str):
        s = sb()
        if s and site in sites_load():
            s.add_domain(site)
        return RedirectResponse("/business/%s?rmsg=%s#ranks" % (site, quote("Now tracking " + site + ". Add searches below.")), 303)

    @app.post("/business/{site}/ranks/add")
    async def ranks_add(site: str, request: Request):
        f = await request.form()
        words = [w.strip().lower() for w in f.getlist("k")] + [w.strip().lower() for w in (f.get("more") or "").replace("\r", "").split("\n")]
        words = list(dict.fromkeys(w[:120] for w in words if w))[:25]
        s, msg = sb(), "Nothing to add."
        if s and words and site in sites_load():
            have = {k["keyword"].lower() for k in s.keywords(site)}
            new = [w for w in words if w not in have]
            if new:
                s.add_keywords(site, new, (f.get("city") or "").strip()[:80])
            msg = "Tracking %d new search%s; positions show in a minute or two." % (len(new), "" if len(new) == 1 else "es")
        return RedirectResponse("/business/%s?rmsg=%s#ranks" % (site, quote(msg)), 303)

    @app.post("/business/{site}/ranks/remove")
    def ranks_remove(site: str, id: int = Form(...)):
        s = sb()
        if s and any(int(k["ID"]) == id for k in s.keywords(site)):
            s.remove([id])
        return RedirectResponse("/business/%s?rmsg=%s#ranks" % (site, quote("Removed.")), 303)

    @app.post("/business/{site}/feeds/add")
    async def feeds_add(site: str, request: Request):
        f = await request.form()
        want = [u for u in f.getlist("u") if u.startswith("https://news.google.com/rss/search?")]
        c = (f.get("custom") or "").strip()
        if c:
            want.append(c if "://" in c else "https://" + c)
        m, ok, bad = mf(), 0, []
        if m and site in sites_load():
            for u in want[:20]:
                good, msg = m.add(site, u)
                ok += good
                if not good:
                    bad.append("%s: %s" % (u[:50], msg))
        msg = "Added %d feed%s." % (ok, "" if ok == 1 else "s") + (" Problems: " + "; ".join(bad) if bad else "")
        return RedirectResponse("/business/%s?fmsg=%s#feeds" % (site, quote(msg)), 303)

    @app.post("/business/{site}/feeds/remove")
    def feeds_remove(site: str, feed_id: int = Form(...)):
        m = mf()
        if m and any(x["id"] == feed_id for x in m.feeds(site)):
            m.remove(feed_id)
        return RedirectResponse("/business/%s?fmsg=%s#feeds" % (site, quote("Removed.")), 303)

    @app.post("/business/{site}/comp")
    def comp_act(site: str, kind: str = Form(...), ident: str = Form(...), title: str = Form(""), act: str = Form(...)):
        d = sites_load()
        if site in d and kind in ("website", "youtube"):
            if act == "add":
                p = d[site]
                if kind == "website":
                    p["competitor_sites"] = list(dict.fromkeys(p.get("competitor_sites", []) + [ident]))
                else:
                    p["competitors"] = list(dict.fromkeys(p.get("competitors", []) + [ident]))
                    if title:
                        p.setdefault("competitor_names", {})[ident] = title
                sites_save(d)
            else:
                with db() as c:
                    c.execute("insert into competitor_dismissed(site,kind,ident) values(%s,%s,%s) on conflict do nothing", (site, kind, ident))
        return RedirectResponse("/business/" + site, 303)

    @app.post("/business/{site}/item")
    def setup_item(site: str, item: str = Form(...), status: str = Form(...)):
        with db() as c:
            if status == "clear":
                c.execute("delete from setup_status where site=%s and item=%s", (site, item))
            elif status in ("done", "skip"):
                c.execute("insert into setup_status(site,item,status) values(%s,%s,%s) on conflict(site,item) do update set status=excluded.status, updated=now()",
                          (site, item, status))
        return RedirectResponse("/business/" + site, 303)
