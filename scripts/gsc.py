import os, json, datetime, urllib.request, urllib.parse, psycopg2
# Daily Search Console pull, using Ed's Google sign-in from the Command Center (GOOGLE_TOKEN, 1-hour access token).
# Saves daily totals (90 days) and the last 28 days by search + page, then turns "almost page 1" searches into Ideas.
D = os.path.dirname(os.path.abspath(__file__))
TOK = os.environ.get("GOOGLE_TOKEN", "").strip()
if not TOK:
    print("gsc: not signed in with Google yet, skipped"); raise SystemExit(0)
sites = json.load(open(D + "/sites.json"))
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()
cur.execute("""
create table if not exists research.gsc_daily(site text, day date, clicks int, impressions int, ctr real, position real, primary key(site, day));
create table if not exists research.gsc_queries(site text, query text, page text, clicks int, impressions int, ctr real, position real,
  start_date date, end_date date);
create index if not exists gsc_queries_site on research.gsc_queries(site);
create table if not exists research.gsc_query_totals(site text, query text, clicks int, impressions int, ctr real, position real, primary key(site, query));
grant select on research.gsc_daily, research.gsc_queries, research.gsc_query_totals to cc;""")
c.commit()


def api(url, body=None):
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": "Bearer " + TOK, "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def match(site, props):
    s = site.lower().removeprefix("www.")
    for want in ("sc-domain:" + s, "https://" + s + "/", "https://www." + s + "/", "http://" + s + "/", "http://www." + s + "/"):
        for p in props:
            if p["siteUrl"].lower() == want and p.get("permissionLevel") != "siteUnverifiedUser":
                return p["siteUrl"]


props = api("https://www.googleapis.com/webmasters/v3/sites").get("siteEntry", [])
end = datetime.date.today() - datetime.timedelta(days=2)   # Search Console data lags about 2 days
for site, cfg in sites.items():
    if "." not in site:
        continue
    prop = match(site, props)
    if not prop:
        print("gsc: %s isn't in this Google account's Search Console" % site); continue
    q = "https://www.googleapis.com/webmasters/v3/sites/%s/searchAnalytics/query" % urllib.parse.quote(prop, safe="")
    rows = api(q, {"startDate": str(end - datetime.timedelta(days=89)), "endDate": str(end), "dimensions": ["date"], "rowLimit": 200}).get("rows", [])
    for r in rows:
        cur.execute("insert into research.gsc_daily values(%s,%s,%s,%s,%s,%s) on conflict(site,day) do update set clicks=excluded.clicks,"
                    "impressions=excluded.impressions, ctr=excluded.ctr, position=excluded.position",
                    (site, r["keys"][0], r["clicks"], r["impressions"], r["ctr"], r["position"]))
    start = end - datetime.timedelta(days=27)
    qr = api(q, {"startDate": str(start), "endDate": str(end), "dimensions": ["query", "page"], "rowLimit": 5000}).get("rows", [])
    cur.execute("delete from research.gsc_queries where site=%s", (site,))
    for r in qr:
        cur.execute("insert into research.gsc_queries values(%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (site, r["keys"][0], r["keys"][1], r["clicks"], r["impressions"], r["ctr"], r["position"], start, end))
    # Per-search totals (search+page rows count a search once per page, so they can't be summed).
    tot = api(q, {"startDate": str(start), "endDate": str(end), "dimensions": ["query"], "rowLimit": 5000}).get("rows", [])
    cur.execute("delete from research.gsc_query_totals where site=%s", (site,))
    for r in tot:
        cur.execute("insert into research.gsc_query_totals values(%s,%s,%s,%s,%s,%s) on conflict do nothing",
                    (site, r["keys"][0], r["clicks"], r["impressions"], r["ctr"], r["position"]))
    # Ideas: searches where the site is close to page 1 (positions 8-30) and people are searching.
    best = {}
    for r in qr:
        k = r["keys"][0]
        if 8 <= r["position"] <= 30 and r["impressions"] >= 10 and (k not in best or r["impressions"] > best[k]["impressions"]):
            best[k] = r
    n = 0
    for k, r in sorted(best.items(), key=lambda x: -x[1]["impressions"])[:25]:
        url = r["keys"][1] + "#search=" + urllib.parse.quote(k)
        raw = {"site": site, "seed": k, "query": k, "page": r["keys"][1], "position": round(r["position"], 1),
               "impressions": r["impressions"], "clicks": r["clicks"], "source": "Search Console"}
        cur.execute("insert into research.discovery_items(kind,url,title,source,raw) values('gsc',%s,%s,'Search Console',%s) "
                    "on conflict(url) do update set raw=excluded.raw, title=excluded.title",
                    (url, 'Almost page 1: "%s" (#%d)' % (k, round(r["position"])), json.dumps(raw)))
        n += 1
    c.commit()
    print("gsc: %s: %d days, %d search+page rows, %d almost-page-1 ideas" % (site, len(rows), len(qr), n))
c.close()
