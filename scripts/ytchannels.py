import os, sys, json, urllib.request, urllib.parse, psycopg2
# Your YouTube channels and competitor channels: channel stats, recent uploads, daily view snapshots.
# sites.json per entry: "channel": "@handle" (yours), "competitors": ["@handle", ...].
# Cost: 3 units per competitor; about 2 units per 50 videos for your own channels. No search calls.
D = os.path.dirname(os.path.abspath(__file__))
KEY = os.environ.get("YT_API_KEY", "").strip()
RECENT = int(os.environ.get("YT_RECENT", "30"))      # competitors: newest uploads
OWN_MAX = int(os.environ.get("YT_OWN_MAX", "250"))   # your channels: full history up to this many (2 units per 50)
if not KEY:
    print("ytchannels: no key, skipped"); sys.exit(0)
sites = json.load(open(D + "/sites.json"))
c = psycopg2.connect(host="postgres", dbname="seo", user="seo", password=os.environ["PGPASSWORD"]); cur = c.cursor()
cur.execute("""
create table if not exists research.yt_channels(channel_id text primary key, handle text, title text, site text, role text,
  subs bigint, views bigint, videos int, fetched_at timestamptz default now());
create table if not exists research.yt_channel_videos(video_id text primary key, channel_id text, title text, published timestamptz,
  views bigint, likes bigint, comments bigint, duration text, first_seen timestamptz default now(), fetched_at timestamptz default now());
create table if not exists research.yt_video_snapshots(video_id text, day date default current_date, views bigint, primary key(video_id, day));
grant select on research.yt_channels, research.yt_channel_videos, research.yt_video_snapshots to cc;
""")


def api(path, **p):
    p["key"] = KEY
    with urllib.request.urlopen("https://www.googleapis.com/youtube/v3/" + path + "?" + urllib.parse.urlencode(p), timeout=20) as r:
        return json.load(r)


todo = []
for site, cfg in sites.items():
    if cfg.get("channel"):
        todo.append((site, "own", cfg["channel"]))
    for h in cfg.get("competitors", []):
        todo.append((site, "competitor", h))

done = vids = newc = 0
for site, role, handle in todo:
    h = handle.strip()
    try:
        p = dict(part="snippet,statistics,contentDetails")
        if h.startswith("UC") and len(h) == 24:
            p["id"] = h
        else:
            p["forHandle"] = h if h.startswith("@") else "@" + h
        items = api("channels", **p).get("items", [])
        if not items:
            print("ytchannels: not found", h); continue
        ch = items[0]; cid = ch["id"]; st = ch.get("statistics", {})
        cur.execute("insert into research.yt_channels(channel_id,handle,title,site,role,subs,views,videos,fetched_at) values(%s,%s,%s,%s,%s,%s,%s,%s,now()) "
                    "on conflict(channel_id) do update set handle=excluded.handle,title=excluded.title,site=excluded.site,role=excluded.role,"
                    "subs=excluded.subs,views=excluded.views,videos=excluded.videos,fetched_at=now()",
                    (cid, h, ch["snippet"].get("title"), site, role, int(st.get("subscriberCount", 0)), int(st.get("viewCount", 0)), int(st.get("videoCount", 0))))
        up = ch["contentDetails"]["relatedPlaylists"]["uploads"]
        want = OWN_MAX if role == "own" else RECENT
        ids, tok = [], None
        while len(ids) < want:
            pl = api("playlistItems", part="contentDetails", playlistId=up, maxResults=min(50, want - len(ids)), **({"pageToken": tok} if tok else {}))
            ids += [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
            tok = pl.get("nextPageToken")
            if not tok:
                break
        allv = []
        for k in range(0, len(ids), 50):
            allv += api("videos", part="snippet,statistics,contentDetails", id=",".join(ids[k:k + 50])).get("items", [])
        if allv:
            for v in allv:
                s, vs = v["snippet"], v.get("statistics", {})
                cur.execute("insert into research.yt_channel_videos(video_id,channel_id,title,published,views,likes,comments,duration) values(%s,%s,%s,%s,%s,%s,%s,%s) "
                            "on conflict(video_id) do update set title=excluded.title,views=excluded.views,likes=excluded.likes,comments=excluded.comments,fetched_at=now() "
                            "returning (xmax = 0)",
                            (v["id"], cid, s.get("title"), s.get("publishedAt"), int(vs.get("viewCount", 0)), int(vs.get("likeCount", 0)),
                             int(vs.get("commentCount", 0)), v.get("contentDetails", {}).get("duration")))
                is_new = cur.fetchone()[0]
                cur.execute("insert into research.yt_video_snapshots(video_id,views) values(%s,%s) on conflict(video_id,day) do update set views=excluded.views",
                            (v["id"], int(vs.get("viewCount", 0))))
                vids += 1
                if role == "competitor" and is_new:   # a competitor's new upload also becomes an idea
                    raw = {"views": int(vs.get("viewCount", 0)), "likes": int(vs.get("likeCount", 0)), "comments": int(vs.get("commentCount", 0)),
                           "channel": s.get("channelTitle"), "published": s.get("publishedAt"), "site": site, "subs": int(st.get("subscriberCount", 0)),
                           "competitor": h}
                    cur.execute("insert into research.discovery_items(kind,url,title,source,raw) values('competitor',%s,%s,'YouTube competitor',%s) on conflict(url) do nothing",
                                ("https://www.youtube.com/watch?v=" + v["id"], s.get("title"), json.dumps(raw)))
                    newc += cur.rowcount
        done += 1
    except Exception as e:
        print("ytchannels fail", h, str(e)[:100].replace(KEY, "***"))
c.commit()
print("ytchannels channels", done, "of", len(todo), "videos", vids, "new competitor uploads", newc)
