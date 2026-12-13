import os, re, json, time, html, urllib.request, urllib.error, psycopg2
# Rumble weekly top videos (site-wide list, first PAGES pages). Matching to sites happens in score.py by seed topics.
# Rumble search is blocked to bots, category pages need JavaScript, and there is no API, so this reads only the
# public /videos listing that robots.txt allows.
D = os.path.dirname(os.path.abspath(__file__))
UA = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()

PAGES = int(os.environ.get("RUMBLE_PAGES", "8"))   # 25 videos a page
pages = {n: "/videos?page=%d&sort=views&date=this-week&duration=long" % n for n in range(1, PAGES + 1)}   # "long" leaves out 24/7 livestreams


def num(s):
    s = (s or "").strip().upper().replace(",", "")
    m = re.match(r"^([\d.]+)([KMB]?)$", s)
    return int(float(m.group(1)) * {"": 1, "K": 1e3, "M": 1e6, "B": 1e9}[m.group(2)]) if m else 0


seen = 0
for cat, path in pages.items():
    try:
        req = urllib.request.Request("https://rumble.com" + path, headers={"User-Agent": UA})
        s = urllib.request.urlopen(req, timeout=20).read().decode("utf-8", "ignore")
    except Exception as e:
        print("rumble fail page", cat, str(e)[:80]); continue
    for rank, art in enumerate(re.findall(r'<article class="video-item.*?</article>', s, re.S), 1):
        href = re.search(r'class="video-item--a" href="(/[^"]+\.html)', art)
        title = re.search(r"<h3 class=video-item--title>(.*?)</h3>", art, re.S)
        if not href or not title:
            continue
        ch = re.search(r'<div class=ellipsis-1>([^<]+)', art)
        when = re.search(r"datetime=([0-9T:+-]+)", art)
        views = re.search(r'video-item--views">\s*([\d.,KMB]+)\s*<', re.sub(r"<svg.*?</svg>", "", art, flags=re.S))
        likes = re.search(r'title="([\d,.KM]+) Likes', art)
        live = "video-item--live" in art
        raw = {"channel": html.unescape(ch.group(1).strip()) if ch else "", "published": when.group(1) if when else "",
               "views": num(views.group(1)) if views else 0, "likes": num(likes.group(1)) if likes else 0,
               "rank": (cat - 1) * 25 + rank, "live": live, "week": time.strftime("%G-W%V")}
        url = "https://rumble.com" + href.group(1)
        cur.execute("insert into research.discovery_items(kind,url,title,source,raw) values('rumble',%s,%s,'Rumble',%s) "
                    "on conflict(url) do update set raw=excluded.raw", (url, html.unescape(title.group(1).strip()), json.dumps(raw)))
        seen += 1
    time.sleep(2)
c.commit()
print("rumble pages", len(pages), "videos", seen)

# ---- your own Rumble channels (sites.json "rumble_channel": "https://rumble.com/c/Name"), stored next to the YouTube channels
sites = json.load(open(D + "/sites.json"))
cur.execute("""
create table if not exists research.yt_channels(channel_id text primary key, handle text, title text, site text, role text,
  subs bigint, views bigint, videos int, fetched_at timestamptz default now());
create table if not exists research.yt_channel_videos(video_id text primary key, channel_id text, title text, published timestamptz,
  views bigint, likes bigint, comments bigint, duration text, first_seen timestamptz default now(), fetched_at timestamptz default now());
create table if not exists research.yt_video_snapshots(video_id text, day date default current_date, views bigint, primary key(video_id, day));
grant select on research.yt_channels, research.yt_channel_videos, research.yt_video_snapshots to cc;
""")
for site, cfg in sites.items():
    u = (cfg.get("rumble_channel") or "").strip()
    m = re.match(r"^https://rumble\.com/(c|user)/([A-Za-z0-9_-]+)/?$", u)
    if not m:
        continue
    try:
        cid = "rumble:" + m.group(2)
        vids, followers = {}, 0
        for pg in range(1, 41):   # the channel's Videos tab, 24 a page; the list is JSON inside the page
            try:
                s = urllib.request.urlopen(urllib.request.Request("%s/videos?page=%d" % (u, pg), headers={"User-Agent": UA}), timeout=20).read().decode("utf-8", "ignore")
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    break
                raise
            j = re.search(r'<rum-videos-grid>\s*<script type="application/json">(.*?)</script>', s, re.S)
            its = [i for i in json.loads(j.group(1)).get("items", []) if i.get("object_type") == "video"] if j else []
            if not its:
                break
            for i in its:
                followers = (i.get("by") or {}).get("followers") or followers
                vids["rumble:" + i["relative_url"]] = (i.get("title") or "", i.get("upload_date"), int(i.get("views") or 0), "PT%dS" % int(i.get("duration") or 0),
                                                      int((i.get("rumble_votes") or {}).get("num_votes_up") or 0), int(i.get("comments") or 0) if str(i.get("comments") or "0").isdigit() else 0)
            time.sleep(1.5)
        cur.execute("insert into research.yt_channels(channel_id,handle,title,site,role,subs,views,videos,fetched_at) values(%s,%s,%s,%s,'own',%s,%s,%s,now()) "
                    "on conflict(channel_id) do update set handle=excluded.handle,site=excluded.site,subs=excluded.subs,views=excluded.views,videos=excluded.videos,fetched_at=now()",
                    (cid, u, "Rumble: " + m.group(2), site, followers, sum(x[2] for x in vids.values()), len(vids)))
        for vid, (title, pub, views, dur, likes, comments) in vids.items():
            cur.execute("insert into research.yt_channel_videos(video_id,channel_id,title,published,views,likes,comments,duration) values(%s,%s,%s,%s,%s,%s,%s,%s) "
                        "on conflict(video_id) do update set title=excluded.title,views=excluded.views,likes=excluded.likes,comments=excluded.comments,duration=excluded.duration,fetched_at=now()",
                        (vid, cid, title, pub, views, likes, comments, dur))
            cur.execute("insert into research.yt_video_snapshots(video_id,views) values(%s,%s) on conflict(video_id,day) do update set views=excluded.views", (vid, views))
        print("rumble channel", m.group(2), "followers", followers, "videos", len(vids))
    except Exception as e:
        print("rumble channel fail", u, str(e)[:80])
c.commit()
