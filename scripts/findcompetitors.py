import os, re, json, time, urllib.request, urllib.parse, psycopg2
from collections import defaultdict
# Suggest competitors per business: websites that keep showing up in search results for its seed topics (SearXNG),
# and YouTube channels that keep showing up in the YouTube results the daily job already saved. Writes suggestions
# only; the Business setup page asks before adding any.
D = os.path.dirname(os.path.abspath(__file__))
KEY = os.environ.get("YT_API_KEY", "").strip()
SEEDS = int(os.environ.get("COMP_SEEDS", "15"))
GAP = float(os.environ.get("SEARX_GAP", "8"))        # seconds between searches, so SearXNG's engines don't throttle it
COOL = float(os.environ.get("SEARX_COOLDOWN", "90")) # wait after a failed search before one retry
FAILS = 0                                            # failures in a row; at 3 the web part stops for this run


def searx(q):
    """One polite search. Returns results, or None when SearXNG is busy (after one cooled-down retry)."""
    global FAILS
    if FAILS >= 3:
        return None
    for attempt in (1, 2):
        try:
            u = "http://searxng:8080/search?" + urllib.parse.urlencode({"q": q, "format": "json"})
            res = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "command-center"}), timeout=60)).get("results", [])
            time.sleep(GAP)
            if res:
                FAILS = 0
                return res
            err = "no results"
        except Exception as e:
            err = str(e)[:60]
        if attempt == 1:
            print("search busy (%s), cooling down %ds: %s" % (err, COOL, q))
            time.sleep(COOL)
    FAILS += 1
    if FAILS >= 3:
        print("SearXNG busy 3 times in a row; skipping the rest of the web search this run (YouTube part still runs)")
    return None
BIG = set("""youtube.com facebook.com instagram.com tiktok.com twitter.com x.com linkedin.com pinterest.com reddit.com quora.com
wikipedia.org amazon.com ebay.com yelp.com google.com apple.com spotify.com medium.com substack.com nih.gov ncbi.nlm.nih.gov
webmd.com healthline.com mayoclinic.org clevelandclinic.org psychologytoday.com verywellmind.com goodreads.com imdb.com
zillow.com realtor.com redfin.com trulia.com homes.com apartments.com rumble.com bing.com yahoo.com duckduckgo.com""".split())
sites = json.load(open(D + "/sites.json"))
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()
cur.execute("""
create table if not exists research.competitor_candidates(site text, kind text, ident text, title text, hits int, evidence text,
  views bigint default 0, updated timestamptz default now(), primary key(site, kind, ident));
grant select on research.competitor_candidates to cc;
""")


def dom(u):
    h = urllib.parse.urlparse(u).netloc.lower().split(":")[0]
    return h[4:] if h.startswith("www.") else h


def big(d):
    return any(d == b or d.endswith("." + b) for b in BIG) or d.endswith(".gov") or d.endswith(".edu")


def api(path, **p):
    p["key"] = KEY
    with urllib.request.urlopen("https://www.googleapis.com/youtube/v3/" + path + "?" + urllib.parse.urlencode(p), timeout=20) as r:
        return json.load(r)


# fill in channel ids for saved YouTube results that lack them (1 quota unit per 50 videos)
if KEY:
    cur.execute("select id, url from research.discovery_items where kind='youtube' and not (raw ? 'channelId')")
    rows = cur.fetchall()
    for k in range(0, len(rows), 50):
        part = rows[k:k + 50]
        ids = {u.split("v=")[-1]: i for i, u in part}
        try:
            for v in api("videos", part="snippet", id=",".join(ids)).get("items", []):
                cur.execute("update research.discovery_items set raw=raw||%s::jsonb where id=%s",
                            (json.dumps({"channelId": v["snippet"]["channelId"]}), ids[v["id"]]))
        except Exception as e:
            print("channel id lookup fail", str(e)[:80].replace(KEY, "***"))
    c.commit()

for site, cfg in sites.items():
    own = dom("https://" + site) if "." in site else ""
    have_sites = {dom(x if "://" in x else "https://" + x) for x in cfg.get("competitor_sites", [])}
    # websites
    hits, seen_for = defaultdict(int), defaultdict(list)
    for seed in cfg.get("seeds", [])[:SEEDS]:
        res = searx(seed)
        if res is None:
            continue
        for d in {dom(r.get("url", "")) for r in res[:30]}:
            if d and d != own and not big(d) and d not in have_sites:
                hits[d] += 1
                seen_for[d].append(seed)
    n = 0
    for d, h in sorted(hits.items(), key=lambda kv: -kv[1]):
        if h < 2 or n >= 15:
            continue
        n += 1
        cur.execute("insert into research.competitor_candidates(site,kind,ident,title,hits,evidence) values(%s,'website',%s,%s,%s,%s) "
                    "on conflict(site,kind,ident) do update set hits=excluded.hits, evidence=excluded.evidence, updated=now()",
                    (site, d, d, h, ", ".join(seen_for[d][:4])))
    # YouTube channels from saved search results
    have = set(cfg.get("competitors", []))
    cur.execute("select channel_id from research.yt_channels where site=%s", (site,))
    mine = {r[0] for r in cur.fetchall()}
    cur.execute("select raw->>'channelId', max(raw->>'channel'), count(*), sum((raw->>'views')::bigint), string_agg(distinct raw->>'seed', ', ') "
                "from research.discovery_items where kind='youtube' and raw->>'site'=%s and raw ? 'channelId' group by 1 order by 3 desc, 4 desc limit 25", (site,))
    yc = 0
    for cid, title, cnt, views, seeds in cur.fetchall():
        if cid in mine or cid in have:
            continue
        yc += 1
        cur.execute("insert into research.competitor_candidates(site,kind,ident,title,hits,evidence,views) values(%s,'youtube',%s,%s,%s,%s,%s) "
                    "on conflict(site,kind,ident) do update set title=excluded.title, hits=excluded.hits, evidence=excluded.evidence, views=excluded.views, updated=now()",
                    (site, cid, title, cnt, seeds or "", views or 0))
    c.commit()
    print("competitors", site, "websites", n, "channels", yc)
