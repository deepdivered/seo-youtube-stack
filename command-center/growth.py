"""Growth: what works on your own channels, from public stats (YouTube Data API and Rumble), with plain suggestions.

Patterns are medians of views per day, so old and new videos compare fairly-ish. Every pattern shows its sample
size and is only stated when both sides have at least MIN videos.
"""
import re, statistics
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from html import escape as e

TZ = ZoneInfo("America/Phoenix")
MIN = 4
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
CSS = """<style>
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px;margin:8px 0}
.kv div{background:#1c1c1c;border-radius:8px;padding:8px}.kv b{font-size:20px;display:block}
.sg{margin:8px 0;padding:8px 10px;border-left:3px solid #2a6;background:#18201c}.sg.warn{border-color:#d93;background:#221d14}
.hb{display:flex;align-items:center;gap:6px;font-size:13px;margin:3px 0}.hb .k{width:110px;flex:none}.hb .b{height:10px;background:#6cf;border-radius:3px}
table.k{width:100%;border-collapse:collapse;font-size:14px}table.k td,table.k th{padding:5px 4px;border-bottom:1px solid #2a2a2a;text-align:left}table.k th{color:#999;font-weight:500}
h2.sec{margin:20px 0 6px;font-size:16px;color:#9cf;text-transform:uppercase;letter-spacing:.06em}
.pills{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.pills a{padding:6px 10px;border-radius:14px;background:#262626;text-decoration:none;font-size:14px}.pills a.on{background:#2a6;color:#fff}
</style>"""


def secs(d):
    m = re.match(r"^P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?$", d or "")
    if not m:
        return None
    dd, h, mi, s = (int(x or 0) for x in m.groups())
    return dd * 86400 + h * 3600 + mi * 60 + s


def num(n):
    n = float(n or 0)
    return "%.1fM" % (n / 1e6) if n >= 1e6 else "%.1fK" % (n / 1e3) if n >= 1e4 else format(int(round(n)), ",")


def med(xs):
    return statistics.median(xs) if xs else 0


def length_bucket(s):
    if s is None or s == 0:
        return None
    return "Short (under 1 min)" if s <= 60 else "1-8 min" if s < 480 else "8-20 min" if s < 1200 else "20+ min"


LENGTHS = ["Short (under 1 min)", "1-8 min", "8-20 min", "20+ min"]


def prep(vs, now):
    out = []
    for v in vs:
        if not v["published"]:
            continue
        days = max(1, (now - v["published"]).days)
        if days < 3:          # too new to judge
            continue
        v = dict(v)
        v["days"] = days
        v["vpd"] = (v["views"] or 0) / days
        v["eng"] = ((v["likes"] or 0) + (v["comments"] or 0)) / v["views"] if v["views"] else 0
        v["len"] = length_bucket(secs(v["duration"]))
        v["dow"] = v["published"].astimezone(TZ).weekday()
        out.append(v)
    return out


def compare(vs, test, label_yes, label_no):
    a = [v["vpd"] for v in vs if test(v)]
    b = [v["vpd"] for v in vs if not test(v)]
    if len(a) < MIN or len(b) < MIN:
        return None
    ma, mb = med(a), med(b)
    if not mb or not ma:
        return None
    r = ma / mb
    return (r, len(a), len(b), label_yes, label_no)


def analyze(vs, rumble=False):
    """Return list of (kind, text) suggestions from one channel's videos."""
    sug = []
    if len(vs) < 2 * MIN:
        return [("warn", "Only %d videos old enough to compare; patterns show once there are %d or more." % (len(vs), 2 * MIN))]
    # length
    by = {}
    for v in vs:
        if v["len"]:
            by.setdefault(v["len"], []).append(v["vpd"])
    ok = {k: med(x) for k, x in by.items() if len(x) >= MIN}
    if len(ok) >= 2:
        best, worst = max(ok, key=ok.get), min(ok, key=ok.get)
        if ok[worst] and ok[best] / ok[worst] >= 1.5:
            sug.append(("ok", "<b>Length:</b> %s videos get %.1f&times; the views per day of %s videos (%d vs %d videos). Make more %s videos." % (
                best, ok[best] / ok[worst], worst, len(by[best]), len(by[worst]), best)))
    # weekday
    byd = {}
    for v in vs:
        byd.setdefault(v["dow"], []).append(v["vpd"])
    okd = {d: med(x) for d, x in byd.items() if len(x) >= MIN}
    if len(okd) >= 3:
        bd = max(okd, key=okd.get)
        rest = med([v["vpd"] for v in vs if v["dow"] != bd])
        if rest and okd[bd] / rest >= 1.4:
            sug.append(("ok", "<b>Upload day:</b> videos posted on %s do %.1f&times; better than other days (%d videos). Try posting on %s." % (
                DAYS[bd], okd[bd] / rest, len(byd[bd]), DAYS[bd])))
    # title patterns
    tests = [
        (lambda v: bool(re.search(r"\d", v["title"] or "")), "titles with a number", "titles without"),
        (lambda v: "?" in (v["title"] or ""), "titles that ask a question", "titles that don't"),
        (lambda v: len(v["title"] or "") <= 50, "short titles (50 characters or less)", "longer titles"),
        (lambda v: bool(re.search(r"\b(how|why|what|best|top|tips|guide|mistakes?)\b", (v["title"] or "").lower())), "how-to or list style titles", "other titles"),
        (lambda v: "|" in (v["title"] or "") or ":" in (v["title"] or ""), "titles split with | or :", "titles without"),
    ]
    for t, yes, no in tests:
        c = compare(vs, t, yes, no)
        if c and (c[0] >= 1.5 or c[0] <= 0.67):
            r, na, nb = c[0], c[1], c[2]
            if r >= 1:
                sug.append(("ok", "<b>Titles:</b> %s get %.1f&times; the views per day of %s (%d vs %d videos)." % (yes, r, no, na, nb)))
            else:
                sug.append(("ok", "<b>Titles:</b> %s get %.1f&times; the views per day of %s (%d vs %d videos)." % (no, 1 / r, yes, nb, na)))
    # topic words: top quarter vs the rest
    q = sorted(vs, key=lambda v: -v["vpd"])
    top, rest = q[: max(3, len(q) // 4)], q[max(3, len(q) // 4):]
    stop = set("the a an and or of to in on for with is are your you my our at by from this that it be how what why".split())
    words = lambda vv: [w for v in vv for w in set(re.findall(r"[a-z][a-z'-]{2,}", (v["title"] or "").lower())) if w not in stop]
    tw, rw = words(top), words(rest)
    lift = []
    for w in set(tw):
        a, b = tw.count(w) / len(top), (rw.count(w) + 0.5) / max(1, len(rest))
        if tw.count(w) >= 2 and a / b >= 2:
            lift.append((a / b, w))
    if lift:
        sug.append(("ok", "<b>Topics that pull views:</b> %s. These words show up far more in your best quarter of videos. Make more on these." % ", ".join(
            "&ldquo;%s&rdquo;" % e(w) for _, w in sorted(lift, reverse=True)[:6])))
    # engagement
    eng = med([v["eng"] for v in vs if v["views"] and v["views"] >= 50])
    com = med([(v["comments"] or 0) / v["views"] for v in vs if v["views"] and v["views"] >= 50])
    if eng:
        if com < 0.002 and not rumble:
            sug.append(("warn", "<b>Comments:</b> about %.2f%% of viewers comment. Ask one direct question early in each video and pin a comment with it; comments help YouTube show the video to more people." % (com * 100)))
        if eng < 0.02:
            sug.append(("warn", "<b>Likes:</b> engagement is %.1f%% of views. A quick ask to like and share around the 1-minute mark usually lifts it." % (eng * 100)))
    # cadence
    pubs = sorted(v["published"] for v in vs)
    if len(pubs) >= 6:
        gaps = [(b - a).days for a, b in zip(pubs[-11:], pubs[-10:])]
        g = med(gaps)
        last = (datetime.now(TZ) - pubs[-1]).days
        if last > max(14, 2 * g):
            sug.append(("warn", "<b>Consistency:</b> the last upload was %d days ago; you usually post every %d days. Regular uploads keep subscribers seeing you." % (last, g)))
    return sug or [("ok", "No strong patterns yet; more data arrives with each daily run.")]


SOURCES = {"YT_SEARCH": "YouTube search", "SUGGESTED": "Suggested videos", "BROWSE": "Home and Subscriptions feed", "EXT_URL": "Outside sites and apps",
           "NO_LINK_OTHER": "Direct or unknown", "PLAYLIST": "Playlists", "SHORTS": "Shorts feed", "CHANNEL": "Your channel page",
           "SUBSCRIBER": "Subscribers", "NOTIFICATION": "Notifications", "YT_OTHER_PAGE": "Other YouTube pages", "END_SCREEN": "End screens",
           "ANNOTATION": "Cards", "HASHTAGS": "Hashtags", "SOUND_PAGE": "Sound pages", "LIVE_REDIRECT": "Live redirects", "YT_PLAYLIST_PAGE": "Playlist pages",
           "VIDEO_REMIXES": "Remixes", "CAMPAIGN_CARD": "Campaign cards", "IMMERSIVE_LIVE": "Live feed", "PRODUCT_PAGE": "Product pages"}


def analytics_html(q, c, byc):
    """Owner-only YouTube Analytics for one own channel, with suggestions. Empty if the channel isn't connected."""
    ch = c["channel_id"]
    d = q("select * from research.yta_daily where channel_id=%s and day > (select max(day) from research.yta_daily where channel_id=%s) - 28", (ch, ch))
    if not d:
        return "<div class=card>&#128274; <b>Watch time and traffic sources</b>: connect this channel on the <a href=/google#yt>Google page</a> (one tap, pick the channel).</div>"
    v = sum(x["views"] for x in d) or 0
    mins = sum(x["minutes"] for x in d) or 0
    pct = sum(x["avg_view_pct"] * x["views"] for x in d) / v if v else 0
    dur = mins * 60 / v if v else 0
    net = sum(x["subs_gained"] - x["subs_lost"] for x in d)
    sh = sum(x["shares"] for x in d)
    b = "<div class=card><b>Last 28 days, from YouTube Analytics</b><div class=kv><div><b>%s</b>views</div><div><b>%s</b>hours watched</div><div><b>%.0f%%</b>of each video watched, on average</div><div><b>%d:%02d</b>average watch</div><div><b>%+d</b>subscribers</div><div><b>%s</b>shares</div></div>" % (
        num(v), num(round(mins / 60)), pct, int(dur) // 60, int(dur) % 60, net, num(sh))
    src = q("select source, views from research.yta_sources where channel_id=%s order by views desc", (ch,))
    tot = sum(x["views"] for x in src) or 1
    if src:
        mx = src[0]["views"] or 1
        b += "<div style='margin-top:8px'><b>Where views come from</b></div>" + "".join(
            "<div class=hb><span class=k>%s</span><span class=b style='width:%dpx'></span><span class=m>%d%%</span></div>" % (
                e(SOURCES.get(x["source"], x["source"].title())), max(4, int(160 * x["views"] / mx)), round(100 * x["views"] / tot)) for x in src[:7])
    terms = q("select term, views from research.yta_search_terms where channel_id=%s order by views desc limit 10", (ch,))
    if terms:
        b += "<div style='margin-top:8px'><b>What people searched on YouTube to find you</b></div><table class=k><tr><th>Search</th><th>Views</th></tr>" + "".join(
            "<tr><td>%s</td><td>%s</td></tr>" % (e(t["term"]), num(t["views"])) for t in terms) + "</table>"
    b += "</div>"
    # suggestions
    sg = []
    share = {x["source"]: x["views"] / tot for x in src}
    if share.get("YT_SEARCH", 0) < 0.15:
        sg.append(("warn", "Only %d%% of views come from YouTube search. Start each title with the exact words people search, say them in the first 30 seconds, and put them in the first line of the description." % round(100 * share.get("YT_SEARCH", 0))))
    else:
        sg.append(("", "%d%% of views come from YouTube search, which is good. Make more videos on the searches listed above; each one is already proven." % round(100 * share["YT_SEARCH"])))
    if share.get("SUGGESTED", 0) >= 0.3:
        sg.append(("", "%d%% come from Suggested videos: YouTube is recommending you next to similar videos. Series and part 2s keep that going." % round(100 * share["SUGGESTED"])))
    if share.get("EXT_URL", 0) >= 0.1:
        sg.append(("", "%d%% come from outside sites (Facebook, your website, email). Keep sharing every new video there." % round(100 * share["EXT_URL"])))
    elif share.get("EXT_URL", 0) < 0.05:
        sg.append(("warn", "Almost no views come from outside YouTube. Post each video to Facebook and embed it on your website and in your newsletter."))
    if pct and pct < 35:
        sg.append(("warn", "People watch about %.0f%% of each video. Cut the intro, open with the payoff in the first 15 seconds, and trim slow parts." % pct))
    elif pct >= 50:
        sg.append(("", "People watch about %.0f%% of each video, which is strong. Longer videos on the same topics should hold up." % pct))
    vids = q("select y.*, v.title from research.yta_videos y left join research.yt_channel_videos v on v.video_id=y.video_id where y.channel_id=%s and y.views >= 20 order by y.avg_view_pct desc", (ch,))
    if len(vids) >= 4:
        top, low = vids[0], vids[-1]
        sg.append(("", "Best held attention: <a href='https://www.youtube.com/watch?v=%s' target=_blank rel=noopener>%s</a> (%.0f%% watched). Make more like it." % (
            e(top["video_id"]), e((top["title"] or top["video_id"])[:60]), top["avg_view_pct"])))
        sg.append(("warn", "Lost viewers fastest: <a href='https://www.youtube.com/watch?v=%s' target=_blank rel=noopener>%s</a> (%.0f%% watched). Check where people drop off in YouTube Studio." % (
            e(low["video_id"]), e((low["title"] or low["video_id"])[:60]), low["avg_view_pct"])))
    if v and net <= 0:
        sg.append(("warn", "No net subscriber growth in 28 days. Ask viewers to subscribe right after a useful moment, not at the start."))
    b += "<div class=card><b>From your analytics</b>" + "".join("<div class='sg %s'>%s</div>" % ("warn" if k == "warn" else "", t) for k, t in sg) + "</div>"
    return b


def register(app, page, db, sites_load):
    def q(sql, args=()):
        try:
            with db() as c:
                return c.execute(sql, args).fetchall()
        except Exception:
            return []

    @app.get("/growth")
    def growth(site: str = ""):
        now = datetime.now(TZ)
        sites = sites_load()
        chs = q("select * from research.yt_channels order by role, subs desc nulls last")
        allv = q("select v.*, (select views from research.yt_video_snapshots s where s.video_id=v.video_id and s.day <= current_date-7 order by day desc limit 1) wk "
                 "from research.yt_channel_videos v")
        byc = {}
        for v in allv:
            byc.setdefault(v["channel_id"], []).append(v)
        b = CSS + "<h1>&#128640; Growth</h1><p class=m>What works on your own channels, from their public stats, and what to do next. Patterns compare views per day, show how many videos they're based on, and appear only with enough videos on both sides.</p>"
        b += "<div class=pills>" + "".join("<a class='%s' href='/growth%s'>%s</a>" % ("on" if site == v else "", ("?site=" + v) if v else "", l)
                                         for v, l in [("", "All")] + [(s, s) for s in sites]) + "</div>"
        own = [c for c in chs if c["role"] == "own" and (not site or c["site"] == site)]
        if not own:
            b += "<div class=card>No channels yet. Add yours in <a href=/business>Business setup</a>; stats arrive with the next daily run.</div>"
        for c in own:
            rumble = c["channel_id"].startswith("rumble:")
            raw = byc.get(c["channel_id"], [])
            vs = prep(raw, now)
            last30 = [v for v in raw if v["published"] and (now - v["published"]).days <= 30]
            gained = sum((v["views"] or 0) - v["wk"] for v in raw if v["wk"] is not None)
            haswk = any(v["wk"] is not None for v in raw)
            b += "<h2 class=sec>%s &middot; %s</h2>" % (e(c["site"] or ""), e(c["title"] or c["handle"] or ""))
            b += "<div class=kv><div><b>%s</b>%s</div><div><b>%s</b>total views</div><div><b>%s</b>videos</div><div><b>%d</b>uploads, last 30 days</div><div><b>%s</b>views, last 7 days</div><div><b>%s</b>typical views/day per video</div></div>" % (
                num(c["subs"]), "followers" if rumble else "subscribers", num(c["views"]), num(c["videos"]), len(last30),
                num(gained) if haswk else "&ndash;", num(med([v["vpd"] for v in vs])))
            if not rumble:
                b += analytics_html(q, c, byc)
            b += "<div class=card><b>Suggestions</b>" + "".join("<div class='sg %s'>%s</div>" % ("warn" if k == "warn" else "", t) for k, t in analyze(vs, rumble)) + "</div>"
            # length chart
            by = {}
            for v in vs:
                if v["len"]:
                    by.setdefault(v["len"], []).append(v["vpd"])
            if by:
                mx = max(med(x) for x in by.values()) or 1
                b += "<div class=card><b>Views per day by length</b> <span class=m>(median, number of videos)</span>" + "".join(
                    "<div class=hb><span class=k>%s</span><span class=b style='width:%dpx'></span><span class=m>%s &middot; %d</span></div>" % (
                        k, max(4, int(200 * med(by[k]) / mx)), num(med(by[k])), len(by[k])) for k in LENGTHS if k in by) + "</div>"
            top = sorted(vs, key=lambda v: -v["vpd"])[:8]
            if top:
                b += "<div class=card><b>Your best videos</b> <span class=m>(views per day since upload)</span><table class=k><tr><th>Video</th><th>Views/day</th><th>Views</th><th>Likes+comments</th></tr>"
                for v in top:
                    url = ("https://rumble.com" + v["video_id"][7:]) if rumble else "https://www.youtube.com/watch?v=" + v["video_id"]
                    b += "<tr><td><a href='%s' target=_blank rel=noopener>%s</a><div class=m>%d days old &middot; %s</div></td><td>%s</td><td>%s</td><td>%.1f%%</td></tr>" % (
                        e(url), e((v["title"] or "")[:70]), v["days"], v["len"] or "", num(v["vpd"]), num(v["views"]), v["eng"] * 100)
                b += "</table><div class=m>Follow-up ideas: a part 2, a Short cut from the best minute, or a Facebook post linking back.</div></div>"
            comps = [x for x in chs if x["role"] == "competitor" and x["site"] == c["site"] and not x["channel_id"].startswith("rumble:")]
            if comps and not rumble:
                b += "<div class=card><b>You vs competitors</b><table class=k><tr><th>Channel</th><th>Subs</th><th>Typical views/day</th><th>Uploads/30 days</th><th>Typical length</th></tr>"
                for x in [c] + comps:
                    xv = prep(byc.get(x["channel_id"], []), now)
                    l30 = len([v for v in byc.get(x["channel_id"], []) if v["published"] and (now - v["published"]).days <= 30])
                    ln = med([secs(v["duration"]) or 0 for v in xv])
                    b += "<tr><td>%s%s</td><td>%s</td><td>%s</td><td>%d</td><td>%s</td></tr>" % (
                        e(x["title"] or ""), " (you)" if x is c else "", num(x["subs"]), num(med([v["vpd"] for v in xv])), l30, "%d min" % (ln // 60) if ln else "&ndash;")
                b += "</table></div>"
            elif not rumble:
                b += "<p class=m>Add 3 to 5 competitor channels in <a href=/business>Business setup</a> to compare against.</p>"
        b += "<p class=m>Website visitors need the site tracking code (see <a href=/business>Business setup</a>). Click-through rate isn't offered by YouTube's API; check it in YouTube Studio.</p>"
        return page("Growth", b)
