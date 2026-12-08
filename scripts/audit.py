import os,re,sys,urllib.request as u,psycopg2,json
SITE=(sys.argv[1] if len(sys.argv)>1 else "https://theheiserteam.com").rstrip("/")
MAX=int(os.environ.get("MAX","150"))
H={"User-Agent":"HeiserSEOAudit/1.0"}
def get(url):
    try:
        r=u.urlopen(u.Request(url,headers=H),timeout=20)
        return r.status,r.read(1500000).decode("utf-8","ignore")
    except u.HTTPError as e: return e.code,""
    except Exception as e: return 0,str(e)
def locs(x): return re.findall(r"<loc>\s*([^<\s]+)\s*</loc>",x)
def pages():
    out=[]
    st,x=get(SITE+"/sitemap_index.xml")
    if st!=200: st,x=get(SITE+"/sitemap.xml")
    for l in locs(x) if st==200 else []:
        if l.endswith(".xml"):
            s2,x2=get(l)
            if s2==200: out+=locs(x2)
        else: out.append(l)
    return list(dict.fromkeys(out or [SITE+"/"]))[:MAX]
def check(url,st,html):
    f=[]
    if st!=200: return [(url,"bad_status_%s"%st,"high",{})]
    t=re.search(r"<title[^>]*>(.*?)</title>",html,re.S|re.I)
    t=t.group(1).strip() if t else ""
    if not t: f.append("missing_title")
    elif len(t)>60: f.append("title_too_long")
    elif len(t)<20: f.append("title_too_short")
    m=re.search(r"<meta[^>]+name=.description.[^>]*content=.([^\"']*)",html,re.I)
    if not m or not m.group(1).strip(): f.append("missing_meta_description")
    elif len(m.group(1))>160: f.append("meta_description_too_long")
    h1=len(re.findall(r"<h1[\s>]",html,re.I))
    if h1==0: f.append("missing_h1")
    if h1>1: f.append("multiple_h1")
    if re.search(r"<meta[^>]+robots[^>]+noindex",html,re.I): f.append("noindex")
    if not re.search(r"rel=.canonical",html,re.I): f.append("missing_canonical")
    na=[i for i in re.findall(r"<img\b[^>]*>",html,re.I) if not re.search(r"\balt=.[^\"']",i,re.I)]
    if na: f.append("images_missing_alt")
    return [(url,i,"medium" if i in("missing_title","missing_h1","noindex") else "low",{"title":t,"count":len(na)} if i=="images_missing_alt" else {"title":t}) for i in f]
if __name__=="__main__":
    c=psycopg2.connect(host="postgres",dbname="seo",user="seo",password=os.environ["PGPASSWORD"])
    cur=c.cursor()
    cur.execute("insert into research.audit_runs(site,tool) values(%s,'audit.py') returning id",(SITE,))
    rid=cur.fetchone()[0]; n=0; k=0
    for url in pages():
        st,html=get(url); n+=1
        for (uu,iss,sev,d) in check(url,st,html):
            cur.execute("insert into research.audit_findings(run_id,url,issue,severity,detail) values(%s,%s,%s,%s,%s)",(rid,uu,iss,sev,json.dumps(d))); k+=1
    cur.execute("update research.audit_runs set finished_at=now() where id=%s",(rid,))
    c.commit(); print("run",rid,"pages",n,"findings",k)
