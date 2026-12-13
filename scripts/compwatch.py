import os, re, json, time, gzip, urllib.request, urllib.parse, psycopg2
# New pages on competitor websites (sites.json "competitor_sites"), from their sitemaps. The first run only records
# what exists; after that, each new page becomes an idea (kind 'competitor_page') so you see what they just published.
D = os.path.dirname(os.path.abspath(__file__))
UA = {"User-Agent": "Mozilla/5.0 (compatible; command-center sitemap check)"}
MAXURLS = 5000
sites = json.load(open(D + "/sites.json"))
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()
cur.execute("""
create table if not exists research.competitor_pages(domain text, url text, first_seen timestamptz default now(), primary key(domain, url));
grant select on research.competitor_pages to cc;
""")


def get(u):
    try:
        r = urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=20)
        b = r.read(8_000_000)
        if u.endswith(".gz") or b[:2] == b"\x1f\x8b":
            b = gzip.decompress(b)
        return r.status, b.decode("utf-8", "ignore")
    except Exception:
        return 0, ""


def urls_for(domain):
    base = "https://" + domain
    maps = []
    st, txt = get(base + "/robots.txt")
    if st == 200:
        maps = re.findall(r"(?im)^\s*sitemap:\s*(\S+)", txt)
    maps = maps or [base + "/sitemap_index.xml", base + "/sitemap.xml", base + "/wp-sitemap.xml"]
    out, seen = [], set()
    while maps and len(out) < MAXURLS and len(seen) < 40:
        m = maps.pop(0)
        if m in seen:
            continue
        seen.add(m)
        st, x = get(m)
        if st != 200:
            continue
        for loc in re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", x):
            loc = loc.replace("&amp;", "&")
            if re.search(r"\.xml(\.gz)?$", loc):
                maps.append(loc)
            else:
                out.append(loc)
        time.sleep(0.5)
    return out


def title_from(u):
    slug = urllib.parse.urlparse(u).path.rstrip("/").split("/")[-1]
    slug = re.sub(r"\.(html?|php|aspx?)$", "", slug)
    return re.sub(r"[-_]+", " ", slug).strip().capitalize() or u


new = 0
done = set()
for site, cfg in sites.items():
    for dom in cfg.get("competitor_sites", []):
        if dom in done:
            continue
        done.add(dom)
        cur.execute("select count(*) from research.competitor_pages where domain=%s", (dom,))
        first = cur.fetchone()[0] == 0
        found = urls_for(dom)
        added = 0
        for u in found:
            cur.execute("insert into research.competitor_pages(domain,url) values(%s,%s) on conflict do nothing", (dom, u))
            if cur.rowcount and not first:
                cur.execute("insert into research.discovery_items(kind,url,title,source,raw) values('competitor_page',%s,%s,%s,%s) on conflict(url) do nothing",
                            (u, title_from(u), dom, json.dumps({"site": site, "competitor": dom})))
                added += cur.rowcount
        new += added
        print("compwatch", dom, "pages", len(found), "first run" if first else "new %d" % added)
        c.commit()
print("compwatch new competitor pages", new)
