import os, json, datetime, urllib.request, urllib.parse, psycopg2
# YouTube Analytics for each channel connected in the Command Center (one sign-in per channel; YT_TOKENS = {channel_id: access token}).
# Saves daily totals (90 days), traffic sources, YouTube search terms and per-video watch stats (28 days),
# and turns search terms people already use to find you into Ideas.
TOK = json.loads(os.environ.get("YT_TOKENS") or "{}")
if not TOK:
    print("ytanalytics: no YouTube channel connected yet, skipped"); raise SystemExit(0)
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()
cur.execute("""
create table if not exists research.yta_daily(channel_id text, day date, views int, minutes int, avg_view_sec int, avg_view_pct real,
  subs_gained int, subs_lost int, likes int, shares int, comments int, primary key(channel_id, day));
create table if not exists research.yta_sources(channel_id text, source text, views int, minutes int, primary key(channel_id, source));
create table if not exists research.yta_search_terms(channel_id text, term text, views int, minutes int, primary key(channel_id, term));
create table if not exists research.yta_videos(channel_id text, video_id text, views int, minutes int, avg_view_sec int, avg_view_pct real,
  likes int, shares int, subs_gained int, primary key(channel_id, video_id));
grant select on research.yta_daily, research.yta_sources, research.yta_search_terms, research.yta_videos to cc;""")
c.commit()
end = datetime.date.today() - datetime.timedelta(days=2)   # analytics lag 1-2 days
s90, s28 = end - datetime.timedelta(days=89), end - datetime.timedelta(days=27)


def rep(tok, **p):
    p.setdefault("ids", "channel==MINE")
    url = "https://youtubeanalytics.googleapis.com/v2/reports?" + urllib.parse.urlencode(p)
    with urllib.request.urlopen(urllib.request.Request(url, headers={"Authorization": "Bearer " + tok}), timeout=60) as r:
        d = json.load(r)
    cols = [h["name"] for h in d.get("columnHeaders", [])]
    return [dict(zip(cols, row)) for row in d.get("rows", []) or []]


sites = dict(cur.execute("select channel_id, site from research.yt_channels where role='own'") or cur.fetchall())
for ch, tok in TOK.items():
    try:
        days = rep(tok, startDate=s90, endDate=end, dimensions="day", metrics="views,estimatedMinutesWatched,averageViewDuration,"
                   "averageViewPercentage,subscribersGained,subscribersLost,likes,shares,comments", sort="day")
        for r in days:
            cur.execute("insert into research.yta_daily values(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict(channel_id,day) do update set "
                        "views=excluded.views, minutes=excluded.minutes, avg_view_sec=excluded.avg_view_sec, avg_view_pct=excluded.avg_view_pct, "
                        "subs_gained=excluded.subs_gained, subs_lost=excluded.subs_lost, likes=excluded.likes, shares=excluded.shares, comments=excluded.comments",
                        (ch, r["day"], r["views"], r["estimatedMinutesWatched"], r["averageViewDuration"], r["averageViewPercentage"],
                         r["subscribersGained"], r["subscribersLost"], r["likes"], r["shares"], r["comments"]))
        src = rep(tok, startDate=s28, endDate=end, dimensions="insightTrafficSourceType", metrics="views,estimatedMinutesWatched", sort="-views")
        cur.execute("delete from research.yta_sources where channel_id=%s", (ch,))
        for r in src:
            cur.execute("insert into research.yta_sources values(%s,%s,%s,%s)", (ch, r["insightTrafficSourceType"], r["views"], r["estimatedMinutesWatched"]))
        terms = rep(tok, startDate=s28, endDate=end, dimensions="insightTrafficSourceDetail", filters="insightTrafficSourceType==YT_SEARCH",
                    metrics="views,estimatedMinutesWatched", sort="-views", maxResults=25)
        cur.execute("delete from research.yta_search_terms where channel_id=%s", (ch,))
        for r in terms:
            cur.execute("insert into research.yta_search_terms values(%s,%s,%s,%s) on conflict do nothing",
                        (ch, r["insightTrafficSourceDetail"], r["views"], r["estimatedMinutesWatched"]))
        vids = rep(tok, startDate=s28, endDate=end, dimensions="video", metrics="views,estimatedMinutesWatched,averageViewDuration,"
                   "averageViewPercentage,likes,shares,subscribersGained", sort="-views", maxResults=50)
        cur.execute("delete from research.yta_videos where channel_id=%s", (ch,))
        for r in vids:
            cur.execute("insert into research.yta_videos values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (ch, r["video"], r["views"], r["estimatedMinutesWatched"], r["averageViewDuration"], r["averageViewPercentage"],
                         r["likes"], r["shares"], r["subscribersGained"]))
        # Ideas: what people type into YouTube search to find you; another video on that exact search is the easiest win.
        n = 0
        for r in terms[:10]:
            if r["views"] < 3:
                continue
            url = "https://www.youtube.com/results?search_query=" + urllib.parse.quote_plus(r["insightTrafficSourceDetail"]) + "#yt-search=" + ch
            raw = {"site": sites.get(ch, ""), "seed": r["insightTrafficSourceDetail"], "query": r["insightTrafficSourceDetail"],
                   "views": r["views"], "minutes": r["estimatedMinutesWatched"], "channel_id": ch, "source": "YouTube Analytics"}
            cur.execute("insert into research.discovery_items(kind,url,title,source,raw) values('yt_search',%s,%s,'YouTube Analytics',%s) "
                        "on conflict(url) do update set raw=excluded.raw, title=excluded.title",
                        (url, 'People find you on YouTube by searching "%s"' % r["insightTrafficSourceDetail"], json.dumps(raw)))
            n += 1
        c.commit()
        print("ytanalytics: %s: %d days, %d sources, %d search terms, %d videos, %d ideas" % (ch, len(days), len(src), len(terms), len(vids), n))
    except Exception as ex:
        c.rollback()
        body = ex.read().decode()[:200] if hasattr(ex, "read") else ""
        print("ytanalytics: %s failed: %s %s" % (ch, ex, body))
c.close()
