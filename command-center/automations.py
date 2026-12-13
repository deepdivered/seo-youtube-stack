"""Automations: scheduled jobs that run the research scripts, with run history.

Jobs run inside this container. Scripts come from a read-only mount (/scripts).
A background thread checks every 30 seconds for due jobs; one job runs at a time.
"""
import os, re, threading, subprocess, time, queue
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
from html import escape as e
from fastapi import Form
from fastapi.responses import RedirectResponse

TZ = ZoneInfo("America/Phoenix")
SCRIPTS = "/scripts"
YT_FILE = "/data/youtube-api-key.txt"
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
STEP_RE = re.compile(r"^[A-Za-z0-9_-]+\.py( [A-Za-z0-9_.=:/-]+)*$")
ENV_RE = re.compile(r"^[A-Z][A-Z0-9_]*=[A-Za-z0-9_.:/-]*$")
BLOCKED_ENV = {"PGPASSWORD", "YT_API_KEY", "MINIFLUX_TOKEN", "GOOGLE_TOKEN", "YT_TOKENS", "PATH", "PYTHONPATH", "HOME"}
MAX_OUT = 20000

SCHEMA = """
create table if not exists automations(id serial primary key, key text unique, name text not null,
  description text not null default '', steps text not null default '', env text not null default '',
  kind text not null default 'daily', at_time text not null default '05:15', weekday int not null default 0,
  every_min int not null default 60, enabled boolean not null default false,
  armed_at timestamptz not null default now(), last_started timestamptz);
create table if not exists runs(id serial primary key, automation_id int references automations(id) on delete cascade,
  name text not null default '', trigger text not null default 'schedule', status text not null default 'queued',
  started timestamptz default now(), finished timestamptz, output text not null default '');
create index if not exists runs_started on runs(started desc);
"""
SEED = [
    ("research", "Daily research", "Find new trends and YouTube videos for each site, read the pages, then score them.",
     "discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\ncompwatch.py\nfeeds.py\ngsc.py\nytanalytics.py\nenrich.py\nscore.py", "YT_MAX_SEARCHES=10", "daily", "05:15", 0, 60),
    ("competitors", "Find competitors", "Suggest competitor websites and YouTube channels for each business; you approve them in Business setup.",
     "findcompetitors.py", "", "weekly", "07:00", 6, 60),
    ("audit", "Site audit", "Crawl each site that allows crawling and record SEO problems.",
     "audit.py https://unbroken.global", "MAX=150", "weekly", "06:00", 0, 60),
]


def lines(s):
    return [x.strip() for x in (s or "").replace("\r", "").split("\n") if x.strip()]


def validate(steps, env):
    bad = [s for s in lines(steps) if not STEP_RE.match(s) or not os.path.isfile(os.path.join(SCRIPTS, s.split()[0]))]
    bad += [x for x in lines(env) if not ENV_RE.match(x) or x.split("=")[0] in BLOCKED_ENV]
    return bad


def last_slot(a, now):
    """Most recent scheduled time at or before now (None for 'every')."""
    try:
        hh, mm = [int(x) for x in a["at_time"].split(":")]
    except Exception:
        hh, mm = 5, 15
    t = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if a["kind"] == "daily":
        return t if t <= now else t - timedelta(days=1)
    if a["kind"] == "weekly":
        t -= timedelta(days=(now.weekday() - a["weekday"]) % 7)
        return t if t <= now else t - timedelta(days=7)
    return None


def next_time(a, now):
    if not a["enabled"]:
        return None
    if a["kind"] == "every":
        base = max(x for x in (a["armed_at"], a["last_started"]) if x)
        return max(now, base + timedelta(minutes=max(5, a["every_min"])))
    s = last_slot(a, now)
    return s + timedelta(days=7 if a["kind"] == "weekly" else 1)


def is_due(a, now):
    if not a["enabled"]:
        return False
    ref = max(x for x in (a["armed_at"], a["last_started"]) if x)
    if a["kind"] == "every":
        return now - ref >= timedelta(minutes=max(5, a["every_min"]))
    s = last_slot(a, now)
    return s > ref and now - s < timedelta(hours=12)   # skip runs missed by more than 12 h


def describe(a):
    if a["kind"] == "daily":
        return "Every day at %s" % a["at_time"]
    if a["kind"] == "weekly":
        return "Every %s at %s" % (DAYS[a["weekday"] % 7], a["at_time"])
    m = a["every_min"]
    return "Every %d minutes" % m if m < 120 or m % 60 else "Every %d hours" % (m // 60)


def fmt(t):
    return t.astimezone(TZ).strftime("%a %b %d, %I:%M %p") if t else "never"


def register(app, page, db):
    Q = queue.Queue()
    busy = set()
    lock = threading.Lock()

    for attempt in range(30):   # wait for Postgres on boot
        try:
            with db() as c:
                c.execute(SCHEMA)
                for k, n, d, st, env, kind, at, wd, ev in SEED:
                    c.execute("insert into automations(key,name,description,steps,env,kind,at_time,weekday,every_min) "
                              "values(%s,%s,%s,%s,%s,%s,%s,%s,%s) on conflict(key) do nothing", (k, n, d, st, env, kind, at, wd, ev))
                c.execute("update automations set steps='audit.py https://unbroken.global' where key='audit' and steps='audit.py'")
                c.execute("update automations set steps=%s where key='research' and steps=%s",
                          ("discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\nenrich.py\nscore.py", "discover.py\nyoutube.py\nenrich.py\nscore.py"))
                c.execute("update automations set steps=%s where key='research' and steps=%s",
                          ("discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\ncompwatch.py\nenrich.py\nscore.py",
                           "discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\nenrich.py\nscore.py"))
                c.execute("update automations set steps=%s where key='research' and steps=%s",
                          ("discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\ncompwatch.py\nfeeds.py\nenrich.py\nscore.py",
                           "discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\ncompwatch.py\nenrich.py\nscore.py"))
                c.execute("update automations set steps=%s where key='research' and steps=%s",
                          ("discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\ncompwatch.py\nfeeds.py\ngsc.py\nenrich.py\nscore.py",
                           "discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\ncompwatch.py\nfeeds.py\nenrich.py\nscore.py"))
                c.execute("update automations set steps=%s where key='research' and steps=%s",
                          ("discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\ncompwatch.py\nfeeds.py\ngsc.py\nytanalytics.py\nenrich.py\nscore.py",
                           "discover.py\nyoutube.py\nytchannels.py\nytsuggest.py\nrumble.py\ncompwatch.py\nfeeds.py\ngsc.py\nenrich.py\nscore.py"))
                c.execute("update automations set enabled=true where key='competitors' and last_started is null and not enabled")
                c.execute("update runs set status='interrupted', finished=now() where status in ('queued','running')")
            break
        except Exception:
            if attempt == 29:
                raise
            time.sleep(2)

    def enqueue(aid, trigger):
        with lock:
            if aid in busy:
                return False
            busy.add(aid)
        with db() as c:
            a = c.execute("select name from automations where id=%s", (aid,)).fetchone()
            r = c.execute("insert into runs(automation_id,name,trigger) values(%s,%s,%s) returning id",
                          (aid, a["name"] if a else "?", trigger)).fetchone()
            c.execute("update automations set last_started=now() where id=%s", (aid,))
        Q.put((aid, r["id"]))
        return True

    def job_env(extra):
        env = {"PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"), "HOME": "/tmp",
               "PGPASSWORD": os.environ.get("CC_SEO_PG_PASSWORD", ""), "PYTHONUNBUFFERED": "1"}
        try:
            env["YT_API_KEY"] = open(YT_FILE).read().strip()
        except Exception:
            pass
        try:
            import app as _A, mflux
            t = mflux.token(db, _A.FER)
            if t:
                env["MINIFLUX_TOKEN"] = t
        except Exception:
            pass
        try:
            import app as _A, gauth
            g = gauth.access_token(db, _A.FER)
            if g:
                env["GOOGLE_TOKEN"] = g
        except Exception:
            pass
        try:
            import app as _A, gauth, json as _json
            yt = gauth.yt_tokens(db, _A.FER)
            if yt:
                env["YT_TOKENS"] = _json.dumps(yt)
        except Exception:
            pass
        for x in lines(extra):
            k, v = x.split("=", 1)
            if k not in BLOCKED_ENV:
                env[k] = v
        return env

    def run_one(aid, rid):
        with db() as c:
            a = c.execute("select * from automations where id=%s", (aid,)).fetchone()
            c.execute("update runs set status='running', started=now() where id=%s", (rid,))
        out, status = "", "ok"
        bad = validate(a["steps"], a["env"])
        if bad:
            out, status = "Refused, invalid steps or settings: %s\n" % ", ".join(bad), "failed"
        else:
            env = job_env(a["env"])
            for step in lines(a["steps"]):
                out += "== %s  %s\n" % (datetime.now(TZ).strftime("%H:%M:%S"), step)
                try:
                    p = subprocess.run(["python3", os.path.join(SCRIPTS, step.split()[0])] + step.split()[1:],
                                       cwd="/tmp", env=env, capture_output=True, text=True, timeout=3 * 3600)
                    out += p.stdout + p.stderr
                    if p.returncode != 0:
                        out += "-- exit code %d, stopping\n" % p.returncode
                        status = "failed"
                        break
                except subprocess.TimeoutExpired:
                    out += "-- timed out after 3 hours, stopping\n"
                    status = "failed"
                    break
                except Exception as ex:
                    out += "-- could not start: %s\n" % ex
                    status = "failed"
                    break
                with db() as c:
                    c.execute("update runs set output=%s where id=%s", (out[-MAX_OUT:], rid))
        with db() as c:
            c.execute("update runs set status=%s, finished=now(), output=%s where id=%s", (status, out[-MAX_OUT:], rid))

    def worker():
        while True:
            aid, rid = Q.get()
            try:
                run_one(aid, rid)
            except Exception as ex:
                try:
                    with db() as c:
                        c.execute("update runs set status='failed', finished=now(), output=output||%s where id=%s",
                                  ("\n-- runner error: %s" % ex, rid))
                except Exception:
                    pass
            finally:
                with lock:
                    busy.discard(aid)

    def ticker():
        while True:
            try:
                now = datetime.now(TZ)
                with db() as c:
                    rows = c.execute("select * from automations where enabled order by id").fetchall()
                    c.execute("delete from runs where started < now() - interval '90 days'")
                for a in rows:
                    if is_due(a, now):
                        enqueue(a["id"], "schedule")
            except Exception:
                pass
            time.sleep(30)

    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=ticker, daemon=True).start()

    # ---------- pages ----------
    BADGE = {"ok": "#3ddc84", "failed": "#ff5252", "running": "#ffb74d", "queued": "#9cf", "interrupted": "#999"}

    def badge(s):
        return "<span style='color:%s;font-weight:600'>%s</span>" % (BADGE.get(s, "#ccc"), e(s))

    def runs_html(where="", args=(), limit=20):
        with db() as c:
            rs = c.execute("select id,name,trigger,status,started,finished from runs %s order by started desc limit %d"
                           % (where, limit), args).fetchall()
        if not rs:
            return "<p class=m>No runs yet.</p>"
        h = ""
        for r in rs:
            dur = ""
            if r["finished"] and r["started"]:
                s = int((r["finished"] - r["started"]).total_seconds())
                dur = " &middot; %dm %02ds" % (s // 60, s % 60)
            h += "<div style='margin:6px 0'><a href=/runs/%d>%s</a> %s<div class=m>%s &middot; %s%s</div></div>" % (
                r["id"], e(r["name"]), badge(r["status"]), fmt(r["started"]), e(r["trigger"]), dur)
        return h

    @app.get("/automations")
    def automations(msg: str = ""):
        now = datetime.now(TZ)
        with db() as c:
            rows = c.execute("select a.*, (select status from runs where automation_id=a.id order by started desc limit 1) last_status "
                             "from automations a order by id").fetchall()
        b = "<h1>&#9201; Automations</h1><p class=m>Jobs run inside the Command Center on Arizona time. One job runs at a time; "
        b += "a run missed by more than 12 hours is skipped.</p>"
        if msg:
            b += "<div class=card>%s</div>" % e(msg)
        for a in rows:
            on = a["enabled"]
            b += "<div class=card><b>%s</b> <span class=m>%s</span><div class=m>%s</div>" % (
                e(a["name"]), "&#9989; on" if on else "&#9898; off", e(a["description"]))
            b += "<div class=m>%s &middot; next: %s &middot; last: %s %s</div>" % (
                describe(a), fmt(next_time(a, now)) if on else "off", fmt(a["last_started"]),
                badge(a["last_status"]) if a["last_status"] else "")
            b += "<div class=m>Steps: %s</div>" % " &rarr; ".join(e(x) for x in lines(a["steps"]))
            b += ("<div style='display:flex;gap:8px'><form method=post action=/automations/%d/toggle style='flex:1'><button class=s>%s</button></form>"
                  "<form method=post action=/automations/%d/run style='flex:1'><button>Run now</button></form>"
                  "<form method=get action=/automations/%d style='flex:1'><button class=s>Edit</button></form></div></div>") % (
                a["id"], "Turn off" if on else "Turn on", a["id"], a["id"])
        b += "<p><a href=/automations/new>+ Add an automation</a></p>"
        b += "<h2 class=sec>Recent runs</h2><div class=card>%s</div>" % runs_html()
        return page("Automations", b)

    FIELDS = ("name", "description", "steps", "env", "kind", "at_time", "weekday", "every_min")

    def edit_form(a, action):
        scripts = sorted(f for f in os.listdir(SCRIPTS) if f.endswith(".py")) if os.path.isdir(SCRIPTS) else []
        opt = lambda v, cur, label: "<option value='%s'%s>%s</option>" % (v, " selected" if str(cur) == str(v) else "", label)
        f = "<form method=post action='%s'>" % action
        f += "<label class=m>Name</label><input name=name required value='%s'>" % e(a.get("name", ""))
        f += "<label class=m>What it does</label><input name=description value='%s'>" % e(a.get("description", ""))
        f += "<label class=m>Steps, one script per line, run in order (available: %s)</label><textarea name=steps rows=4>%s</textarea>" % (
            e(", ".join(scripts)), e(a.get("steps", "")))
        f += "<label class=m>Settings for the scripts, NAME=value per line (no passwords)</label><textarea name=env rows=2>%s</textarea>" % e(a.get("env", ""))
        f += "<label class=m>When</label><select name=kind>%s%s%s</select>" % (
            opt("daily", a.get("kind"), "Every day"), opt("weekly", a.get("kind"), "Every week"), opt("every", a.get("kind"), "Every N minutes"))
        f += "<label class=m>Time (daily and weekly, 24 h)</label><input name=at_time type=time value='%s'>" % e(a.get("at_time", "05:15"))
        f += "<label class=m>Day (weekly)</label><select name=weekday>%s</select>" % "".join(opt(i, a.get("weekday", 0), d) for i, d in enumerate(DAYS))
        f += "<label class=m>Minutes between runs (every N minutes, 5 or more)</label><input name=every_min type=number min=5 value='%s'>" % e(str(a.get("every_min", 60)))
        return f + "<button>Save</button></form>"

    def clean(form):
        d = dict(form)
        d["steps"] = "\n".join(lines(d.get("steps")))
        d["env"] = "\n".join(lines(d.get("env")))
        d["kind"] = d.get("kind") if d.get("kind") in ("daily", "weekly", "every") else "daily"
        d["at_time"] = d.get("at_time") if re.match(r"^([01]\d|2[0-3]):[0-5]\d$", d.get("at_time") or "") else "05:15"
        d["weekday"] = int(d.get("weekday") or 0) % 7
        d["every_min"] = max(5, int(d.get("every_min") or 60))
        return d

    @app.get("/automations/new")
    def auto_new_form():
        return page("New automation", "<p><a href=/automations>&larr; Automations</a></p><h1>New automation</h1><div class=card>%s</div>"
                    % edit_form({"kind": "daily", "at_time": "05:15", "every_min": 60}, "/automations/new"))

    @app.post("/automations/new")
    def auto_new(name: str = Form(...), description: str = Form(""), steps: str = Form(""), env: str = Form(""),
                 kind: str = Form("daily"), at_time: str = Form("05:15"), weekday: str = Form("0"), every_min: str = Form("60")):
        d = clean(locals())
        bad = validate(d["steps"], d["env"])
        if bad or not d["steps"]:
            return RedirectResponse("/automations?msg=" + ("Not saved. Check these lines: " + ", ".join(bad) if bad else "Not saved: add at least one step."), 303)
        with db() as c:
            c.execute("insert into automations(name,description,steps,env,kind,at_time,weekday,every_min) values(%s,%s,%s,%s,%s,%s,%s,%s)",
                      tuple(d[k] for k in FIELDS))
        return RedirectResponse("/automations?msg=Saved. It is off until you turn it on.", 303)

    @app.get("/automations/{i}")
    def auto_edit(i: int):
        with db() as c:
            a = c.execute("select * from automations where id=%s", (i,)).fetchone()
        if not a:
            return RedirectResponse("/automations", 303)
        b = "<p><a href=/automations>&larr; Automations</a></p><h1>Edit: %s</h1><div class=card>%s</div>" % (e(a["name"]), edit_form(a, "/automations/%d" % i))
        b += "<h2 class=sec>Runs of this job</h2><div class=card>%s</div>" % runs_html("where automation_id=%s", (i,), 30)
        b += "<form method=post action=/automations/%d/delete onsubmit=\"return confirm('Delete this automation and its run history?')\"><button class=d>Delete</button></form>" % i
        return page("Edit automation", b)

    @app.post("/automations/{i}")
    def auto_save(i: int, name: str = Form(...), description: str = Form(""), steps: str = Form(""), env: str = Form(""),
                  kind: str = Form("daily"), at_time: str = Form("05:15"), weekday: str = Form("0"), every_min: str = Form("60")):
        d = clean({k: v for k, v in locals().items() if k != "i"})
        bad = validate(d["steps"], d["env"])
        if bad or not d["steps"]:
            return RedirectResponse("/automations?msg=" + ("Not saved. Check these lines: " + ", ".join(bad) if bad else "Not saved: add at least one step."), 303)
        with db() as c:
            c.execute("update automations set name=%s,description=%s,steps=%s,env=%s,kind=%s,at_time=%s,weekday=%s,every_min=%s,armed_at=now() where id=%s",
                      tuple(d[k] for k in FIELDS) + (i,))
        return RedirectResponse("/automations?msg=Saved.", 303)

    @app.post("/automations/{i}/toggle")
    def auto_toggle(i: int):
        with db() as c:
            c.execute("update automations set enabled=not enabled, armed_at=now() where id=%s", (i,))
        return RedirectResponse("/automations", 303)

    @app.post("/automations/{i}/run")
    def auto_run(i: int):
        ok = enqueue(i, "manual")
        return RedirectResponse("/automations?msg=" + ("Started. Refresh to follow it under Recent runs." if ok else "That job is already queued or running."), 303)

    @app.post("/automations/{i}/delete")
    def auto_del(i: int):
        with db() as c:
            c.execute("delete from automations where id=%s", (i,))
        return RedirectResponse("/automations?msg=Deleted.", 303)

    @app.get("/runs/{i}")
    def run_view(i: int):
        with db() as c:
            r = c.execute("select * from runs where id=%s", (i,)).fetchone()
        if not r:
            return RedirectResponse("/automations", 303)
        refresh = "<meta http-equiv=refresh content=10>" if r["status"] in ("queued", "running") else ""
        b = "%s<p><a href=/automations>&larr; Automations</a></p><h1>%s</h1><div class=m>%s &middot; started %s &middot; finished %s &middot; %s</div>" % (
            refresh, e(r["name"]), badge(r["status"]), fmt(r["started"]), fmt(r["finished"]), e(r["trigger"]))
        b += "<div class=card><pre>%s</pre></div>" % e(r["output"] or "(no output yet)")
        return page("Run", b)

    # for the dashboard and, later, the connector
    def summary():
        with db() as c:
            return c.execute("select r.name,r.status,r.started,r.finished from runs r order by started desc limit 4").fetchall()
    return summary
