import os,sys,json,psycopg2,trendspyg as t
D=os.path.dirname(os.path.abspath(__file__))
sites=json.load(open(D+"/sites.json"))
only=sys.argv[1] if len(sys.argv)>1 else None
c=psycopg2.connect(host="postgres",dbname="seo",user="seo",password=os.environ["PGPASSWORD"]);cur=c.cursor()
def topic(site,k,src):
    cur.execute("insert into research.topics(site,keyword,source) values(%s,%s,%s) on conflict(site,keyword) do nothing returning id",(site,k.lower(),src))
    r=cur.fetchone()
    if r: return r[0],True
    cur.execute("select id from research.topics where site=%s and keyword=%s",(site,k.lower())); return cur.fetchone()[0],False
new=0
for site,cfg in sites.items():
    if only and only!=site: continue
    for s in cfg.get("seeds",[]):
        topic(site,s,"seed")
        try:
            for x in t.get_keyword_suggestions(s):
                if topic(site,x["title"],"trends_suggest")[1]: new+=1
        except Exception as e: print("suggest fail",site,s,e)
items=0
if not only:
    try:
        for tr in t.download_google_trends_rss(geo="US"):
            name=tr.get("trend") or tr.get("title") or ""
            if not name: continue
            tid,_=topic("_global",name,"trends_rss")
            for a in tr.get("news_articles") or tr.get("articles") or []:
                url=a.get("url") or a.get("link")
                if not url: continue
                cur.execute("insert into research.discovery_items(topic_id,kind,url,title,source,raw) values(%s,'trend_news',%s,%s,%s,%s) on conflict(url) do nothing",(tid,url,a.get("headline") or a.get("title"),a.get("source"),json.dumps(a))); items+=cur.rowcount
    except Exception as e: print("rss fail",e)
c.commit();print("new topics",new,"new items",items)
