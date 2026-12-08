import os,json,re,psycopg2
c=psycopg2.connect(host="postgres",dbname="seo",user="seo",password=os.environ["PGPASSWORD"]);cur=c.cursor()
sites=json.load(open(os.path.dirname(os.path.abspath(__file__))+"/sites.json"))
seeds=[(s,sd.lower(),set(re.findall(r"\w+",sd.lower()))) for s,cfg in sites.items() for sd in cfg.get("seeds",[])]
cur.execute("select id,title,raw,extract(epoch from now()-discovered_at)/3600 from research.discovery_items where status='new' and id not in(select item_id from research.scores)")
n=0
for iid,title,raw,age in cur.fetchall():
    age=float(age);raw=raw or {}
    text=((title or "")+" "+json.dumps(raw.get("enriched",{}))).lower()
    tw=set(re.findall(r"\w+",text))
    hits=[sd for _,sd,ws in seeds if ws<=tw]
    f={"matched_seeds":hits,"age_hours":round(age,1),"enriched":"enriched" in raw,"heuristic":True}
    sc=min(80,len(hits)*40)+max(0,15-age/8)+(5 if f["enriched"] else 0)
    cur.execute("insert into research.scores(item_id,score,factors) values(%s,%s,%s)",(iid,round(sc,1),json.dumps(f)))
    cur.execute("update research.discovery_items set status='scored' where id=%s",(iid,));n+=1
c.commit();print("scored",n)
