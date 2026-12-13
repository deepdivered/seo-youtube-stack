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
        b = "<h1>Sites and channels</h1><p class=m>What the daily research job covers. An entry can be a website, a YouTube channel, or both. Changes are saved straight to its list.</p>"
        for name, c in d.items():
            seeds = c.get("seeds", [])
            b += ("<div class=card><b>%s</b><br><span class=m>%s</span><br><span class=m>%d seed topics</span>"
                  "<pre>%s</pre><a href='/sites/edit?name=%s'>Edit</a></div>") % (
                e(name), e(" | ".join(x for x in [c.get("type", "website"), c.get("channel", ""), c.get("goal", ""), c.get("owner", "")] if x)), len(seeds),
                e("\n".join(seeds[:6]) + ("\n..." if len(seeds) > 6 else "")), e(name))
        b += ("<div class=card><h2>Add a site or channel</h2><form method=post action=/sites/add>"
              "<label class=m>Website address (like example.com), or a name for a channel with no website</label><input name=name required>"
              "<label class=m>Seed topics (one per line)</label><textarea name=seeds rows=5></textarea>"
              "<button>Add</button></form></div>")
        return page("Sites", b)

    @app.post("/sites/add")
    def add(name: str = Form(...), seeds: str = Form("")):
        d = load()
        n = name.strip().lower()
        if n and n not in d:
            d[n] = {"seeds": lines(seeds)}
            save(d)
        return RedirectResponse("/business/" + n, 303)

    @app.get("/sites/edit")
    def edit(name: str):
        d = load()
        c = d.get(name)
        if c is None:
            return RedirectResponse("/sites", 303)
        tags = "\n".join("%s = %s" % (k, v) for k, v in c.get("tags", {}).items())
        b = ("<h1>%s</h1><div class=card><form method=post action=/sites/save><input type=hidden name=name value='%s'>"
             "<label class=m>Type</label><select name=type><option value=website%s>Website (with or without a channel)</option><option value=channel%s>YouTube channel only, no website</option></select>"
             "<label class=m>Your YouTube channel (@handle)</label><input name=channel value='%s' placeholder='@yourchannel'>"
             "<label class=m>Competitor channels (one @handle per line)</label><textarea name=competitors rows=3>%s</textarea>"
             "<label class=m>Your Rumble channel (link like https://rumble.com/c/Name)</label><input name=rumble_channel value='%s'>"
             "<label class=m>Goal</label><input name=goal value='%s'>"
             "<label class=m>Owner or client</label><input name=owner value='%s'>"
             "<label class=m>Seed topics (one per line)</label><textarea name=seeds rows=14>%s</textarea>"
             "<label class=m>Tags (optional, one per line as: topic = tag)</label><textarea name=tags rows=6>%s</textarea>"
             "<button>Save</button></form></div>"
             "<form method=post action=/sites/delete onsubmit=\"return confirm('Remove this site from the research list?')\">"
             "<input type=hidden name=name value='%s'><button class=d>Remove site</button></form>") % (
            e(name), e(name), "" if c.get("type") == "channel" else " selected", " selected" if c.get("type") == "channel" else "",
            e(c.get("channel", "")), e("\n".join(c.get("competitors", []))), e(c.get("rumble_channel", "")), e(c.get("goal", "")), e(c.get("owner", "")), e("\n".join(c.get("seeds", []))), e(tags), e(name))
        return page("Edit site", b)

    @app.post("/sites/save")
    def save_site(name: str = Form(...), goal: str = Form(""), owner: str = Form(""), seeds: str = Form(""), tags: str = Form(""),
                  type: str = Form("website"), channel: str = Form(""), competitors: str = Form(""), rumble_channel: str = Form("")):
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
            fix = lambda h: h if h.startswith("@") or (h.startswith("UC") and len(h) == 24) else "@" + h
            comp = [fix(h.strip().split("/")[-1]) for h in lines(competitors)]
            if comp:
                c["competitors"] = comp
            else:
                c.pop("competitors", None)
            ch = channel.strip().split("/")[-1]
            for k, v in (("goal", goal.strip()), ("owner", owner.strip()), ("channel", fix(ch) if ch else ""),
                         ("type", "channel" if type == "channel" else ""),
                         ("rumble_channel", rumble_channel.strip().split("?")[0].rstrip("/") if rumble_channel.strip().startswith("https://rumble.com/") else "")):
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
