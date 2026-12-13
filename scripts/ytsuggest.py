import os, json, time, urllib.request, urllib.parse, psycopg2
# What people type into YouTube search: YouTube autocomplete for each seed topic, plus a few question/modifier forms.
# Free, no API key, no quota. About 5 requests per seed, 0.4 s apart.
D = os.path.dirname(os.path.abspath(__file__))
FORMS = ["%s", "how to %s", "%s for beginners", "%s vs", "why %s"]
sites = json.load(open(D + "/sites.json"))
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()
cur.execute("""
create table if not exists research.yt_suggestions(site text, seed text, phrase text, first_seen timestamptz default now(),
  last_seen timestamptz default now(), times_seen int default 1, primary key(site, phrase));
grant select on research.yt_suggestions to cc;
""")
n = new = 0
LOCAL = {"realestate", "food", "homeservices", "health"}
for site, cfg in sites.items():
    area = (cfg.get("area") or "").split(",")[0].strip().lower()
    forms = FORMS + (["%s " + area] if area and (cfg.get("local") or cfg.get("category") in LOCAL) and area not in ("online", "worldwide") else [])
    for seed in cfg.get("seeds", []):
        for f in forms:
            q = f % seed.lower()
            try:
                u = "https://suggestqueries.google.com/complete/search?" + urllib.parse.urlencode({"client": "firefox", "ds": "yt", "hl": "en", "gl": "us", "q": q})
                with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=10) as r:
                    phrases = json.loads(r.read().decode("utf-8", "ignore"))[1]
            except Exception as e:
                print("ytsuggest fail", q, str(e)[:60]); time.sleep(2); continue
            for p in phrases:
                p = p.strip().lower()
                if not p or p == q:
                    continue
                cur.execute("insert into research.yt_suggestions(site,seed,phrase) values(%s,%s,%s) on conflict(site,phrase) do update "
                            "set last_seen=now(), times_seen=research.yt_suggestions.times_seen+(case when research.yt_suggestions.last_seen < now()-interval '20 hours' then 1 else 0 end) "
                            "returning (xmax = 0)", (site, seed.lower(), p))
                new += 1 if cur.fetchone()[0] else 0
                n += 1
            time.sleep(0.4)
    c.commit()
print("ytsuggest phrases", n, "new", new)
