import json
from html import escape as e
from fastapi import Form
from fastapi.responses import RedirectResponse, JSONResponse

F = "/data/sites.json"   # the same file the daily research job reads

def load():
    try:
        return json.load(open(F))
    except Exception:
        return {}

def save(d):
    with open(F, "w") as f:
        json.dump(d, f, indent=1)

def lines(s):
    return [x.strip() for x in s.replace("\r", "").split("\n") if x.strip()]

def register(app, page):
    app.router.routes = [r for r in app.router.routes if not getattr(r, "path", "").startswith("/sites")]

    @app.get("/sites")
    def sites():
        d = load()
        b = "<h1>Sites</h1><p class=m>These are the sites the daily research job uses. Changes here are saved straight to its list.</p>"
        for name, c in d.items():
            seeds = c.get("seeds", [])
            b += ("<div class=card><b>%s</b><br><span class=m>%s</span><br><span class=m>%d seed topics</span>"
                  "<pre>%s</pre><a href='/sites/edit?name=%s'>Edit</a></div>") % (
                e(name), e(" | ".join(x for x in [c.get("goal", ""), c.get("owner", "")] if x)), len(seeds),
                e("\n".join(seeds[:6]) + ("\n..." if len(seeds) > 6 else "")), e(name))
        b += ("<div class=card><h2>Add a site</h2><form method=post action=/sites/add>"
              "<label class=m>Site address (like example.com)</label><input name=name required>"
              "<label class=m>Seed topics (one per line)</label><textarea name=seeds rows=5></textarea>"
              "<button>Add site</button></form></div>")
        return page("Sites", b)

    @app.post("/sites/add")
    def add(name: str = Form(...), seeds: str = Form("")):
        d = load()
        n = name.strip().lower()
        if n and n not in d:
            d[n] = {"seeds": lines(seeds)}
            save(d)
        return RedirectResponse("/sites/edit?name=" + n, 303)

    @app.get("/sites/edit")
    def edit(name: str):
        d = load()
        c = d.get(name)
        if c is None:
            return RedirectResponse("/sites", 303)
        tags = "\n".join("%s = %s" % (k, v) for k, v in c.get("tags", {}).items())
        b = ("<h1>%s</h1><div class=card><form method=post action=/sites/save><input type=hidden name=name value='%s'>"
             "<label class=m>Goal</label><input name=goal value='%s'>"
             "<label class=m>Owner or client</label><input name=owner value='%s'>"
             "<label class=m>Seed topics (one per line)</label><textarea name=seeds rows=14>%s</textarea>"
             "<label class=m>Tags (optional, one per line as: topic = tag)</label><textarea name=tags rows=6>%s</textarea>"
             "<button>Save</button></form></div>"
             "<form method=post action=/sites/delete onsubmit=\"return confirm('Remove this site from the research list?')\">"
             "<input type=hidden name=name value='%s'><button class=d>Remove site</button></form>") % (
            e(name), e(name), e(c.get("goal", "")), e(c.get("owner", "")), e("\n".join(c.get("seeds", []))), e(tags), e(name))
        return page("Edit site", b)

    @app.post("/sites/save")
    def save_site(name: str = Form(...), goal: str = Form(""), owner: str = Form(""), seeds: str = Form(""), tags: str = Form("")):
        d = load()
        if name in d:
            c = d[name]
            c["seeds"] = lines(seeds)
            t = {}
            for ln in lines(tags):
                if "=" in ln:
                    k, v = ln.split("=", 1)
                    t[k.strip()] = v.strip()
            if t:
                c["tags"] = t
            else:
                c.pop("tags", None)
            for k, v in (("goal", goal.strip()), ("owner", owner.strip())):
                if v:
                    c[k] = v
                else:
                    c.pop(k, None)
            save(d)
        return RedirectResponse("/sites", 303)

    @app.post("/sites/delete")
    def delete(name: str = Form(...)):
        d = load()
        if d.pop(name, None) is not None:
            save(d)
        return RedirectResponse("/sites", 303)

    @app.get("/sites.json")
    def sites_json():
        return JSONResponse(load())
