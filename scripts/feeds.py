import os, re, json, html, urllib.request, psycopg2
# New articles from Miniflux into Ideas. Each business's feeds live in a Miniflux category named like the business
# (the Command Center's Business setup page manages them). Remembers the last entry seen, so each article comes in once.
D = os.path.dirname(os.path.abspath(__file__))
TOK = os.environ.get("MINIFLUX_TOKEN", "").strip()
BASE = os.environ.get("MINIFLUX_URL", "http://YOUR-SERVER-IP:3014")
if not TOK:
    print("feeds: no Miniflux key, skipped"); raise SystemExit(0)
sites = json.load(open(D + "/sites.json"))
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()
cur.execute("create table if not exists research.feed_state(site text primary key, last_entry bigint default 0); grant select on research.feed_state to cc;")


def api(path):
    with urllib.request.urlopen(urllib.request.Request(BASE + path, headers={"X-Auth-Token": TOK, "User-Agent": "command-center"}), timeout=30) as r:
        return json.load(r)


cats = {x["title"].lower(): x["id"] for x in api("/v1/categories")}
total = 0
for site in sites:
    cid = cats.get(site.lower())
    if not cid:
        continue
    cur.execute("insert into research.feed_state(site) values(%s) on conflict do nothing", (site,))
    cur.execute("select last_entry from research.feed_state where site=%s", (site,))
    last = cur.fetchone()[0]
    n, top = 0, last
    while True:
        d = api("/v1/entries?category_id=%d&after_entry_id=%d&order=id&direction=asc&limit=100" % (cid, top))
        es = d.get("entries", [])
        for x in es:
            top = max(top, x["id"])
            text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x.get("content") or ""))).strip()[:500]
            cur.execute("insert into research.discovery_items(kind,url,title,source,raw) values('feed',%s,%s,%s,%s) on conflict(url) do nothing",
                        (x["url"], x["title"], (x.get("feed") or {}).get("title", ""),
                         json.dumps({"site": site, "feed": (x.get("feed") or {}).get("title", ""), "published": x.get("published_at"), "summary": text})))
            n += cur.rowcount
        if len(es) < 100:
            break
    cur.execute("update research.feed_state set last_entry=%s where site=%s", (top, site))
    c.commit()
    total += n
    print("feeds", site, "new", n)
print("feeds total new", total)
