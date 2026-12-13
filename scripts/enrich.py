import os,re,json,psycopg2,urllib.request as u
LIMIT=int(os.environ.get("LIMIT","20"));MAXTRY=3
c=psycopg2.connect(host="postgres",dbname="seo",user="seo",password=os.environ["PGPASSWORD"]);cur=c.cursor()
cur.execute("insert into research.enrichment_queue(item_id,task) select id,'fetch_page' from research.discovery_items where status='new' and kind in ('trend_news','competitor_page') on conflict do nothing")
cur.execute("select q.id,q.item_id,d.url from research.enrichment_queue q join research.discovery_items d on d.id=q.item_id where q.status in('pending','retry') and q.run_after<=now() order by q.id limit %s",(LIMIT,))
ok=bad=0
for qid,iid,url in cur.fetchall():
    try:
        h=u.urlopen(u.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=15).read(400000).decode("utf-8","ignore")
        t=re.search(r"<title[^>]*>(.*?)</title>",h,re.S|re.I);d=re.search(r"<meta[^>]+name=.description.[^>]*content=.([^\"']*)",h,re.I)
        info={"page_title":t.group(1).strip() if t else "","description":d.group(1).strip() if d else "","words":len(re.sub(r"<[^>]+>"," ",h).split())}
        cur.execute("update research.discovery_items set raw=coalesce(raw,'{}'::jsonb)||%s::jsonb where id=%s",(json.dumps({"enriched":info}),iid))
        cur.execute("update research.enrichment_queue set status='done',updated_at=now() where id=%s",(qid,));ok+=1
    except Exception as e:
        cur.execute("update research.enrichment_queue set attempts=attempts+1,last_error=%s,status=case when attempts+1>=%s then 'failed' else 'retry' end,run_after=now()+interval '6 hours',updated_at=now() where id=%s",(str(e)[:200],MAXTRY,qid));bad+=1
c.commit();print("enriched",ok,"failed",bad)
