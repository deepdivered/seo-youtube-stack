import os, sys, json, urllib.request, urllib.parse, psycopg2
# YouTube discovery: top videos per seed topic. Budget: YT_MAX_SEARCHES searches per run (each costs 100 units; 10,000 units/day).
D = os.path.dirname(os.path.abspath(__file__))
KEY = os.environ.get("YT_API_KEY", "").strip()
MAX = int(os.environ.get("YT_MAX_SEARCHES") or (sys.argv[1] if len(sys.argv) > 1 else 10))
if not KEY:
    print("youtube: no key, skipped"); sys.exit(0)
sites = json.load(open(D + "/sites.json"))
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()

def api(path, **p):
    p["key"] = KEY
    with urllib.request.urlopen("https://www.googleapis.com/youtube/v3/" + path + "?" + urllib.parse.urlencode(p), timeout=20) as r:
        return json.load(r)

searches = new = 0
# Take turns between businesses, and start each day further along each list, so every topic gets searched in turn.
import datetime, itertools
day = datetime.date.today().toordinal()
lists = []
for site, cfg in sites.items():
    seeds = cfg.get("seeds", [])
    if seeds:
        k = (day * max(1, MAX // max(1, len(sites)))) % len(seeds)
        lists.append([(site, x) for x in seeds[k:] + seeds[:k]])
order = [p for grp in itertools.zip_longest(*lists) for p in grp if p]
for site, seed in order:
    if True:
        if searches >= MAX:
            break
        cur.execute("select id from research.topics where site=%s and keyword=%s", (site, seed.lower()))
        r = cur.fetchone()
        if not r:
            continue
        searches += 1
        try:
            ids = [i["id"]["videoId"] for i in api("search", part="id", q=seed, type="video", order="viewCount", maxResults=10).get("items", [])]
            if not ids:
                continue
            vs = api("videos", part="snippet,statistics", id=",".join(ids)).get("items", [])
            subs = {}
            try:  # subscriber counts, 1 quota unit for up to 50 channels
                chs = ",".join(sorted({v["snippet"]["channelId"] for v in vs}))
                subs = {x["id"]: int(x.get("statistics", {}).get("subscriberCount", 0)) for x in api("channels", part="statistics", id=chs).get("items", [])}
            except Exception:
                pass
            for v in vs:
                s, st = v["snippet"], v.get("statistics", {})
                raw = {"subs": subs.get(s.get("channelId"), 0), "channelId": s.get("channelId"), "views": int(st.get("viewCount", 0)), "likes": int(st.get("likeCount", 0)), "comments": int(st.get("commentCount", 0)),
                       "channel": s.get("channelTitle"), "published": s.get("publishedAt"), "seed": seed, "site": site}
                cur.execute("insert into research.discovery_items(topic_id,kind,url,title,source,raw) values(%s,'youtube',%s,%s,'YouTube',%s) on conflict(url) do nothing",
                            (r[0], "https://www.youtube.com/watch?v=" + v["id"], s.get("title"), json.dumps(raw)))
                new += cur.rowcount
        except Exception as e:
            print("youtube fail", seed, str(e)[:100].replace(KEY, "***"))
c.commit()
print("youtube searches", searches, "new items", new)
