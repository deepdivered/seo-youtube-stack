"""Optional page themes. Setting 'theme' in Settings, General: cyberpunk (default) or classic."""
import time

_cache = {"t": 0, "v": "cyberpunk"}

CYBER = """<link rel=preconnect href=https://fonts.googleapis.com><link rel=stylesheet href='https://fonts.googleapis.com/css2?family=Orbitron:wght@600;800&family=Share+Tech+Mono&display=swap'>
<style>
:root{--bg:#07060d;--cy:#00f0ff;--mg:#ff2a6d;--yl:#fcee0a;--gn:#39ff14;--dim:#8a8fb5;--panel:rgba(12,10,28,.88)}
html body{background:var(--bg);color:#d8e6ff;font-family:'Share Tech Mono',ui-monospace,Menlo,Consolas,monospace;
  background-image:linear-gradient(rgba(0,240,255,.05) 1px,transparent 1px),linear-gradient(90deg,rgba(255,42,109,.05) 1px,transparent 1px);
  background-size:34px 34px;background-attachment:fixed}
html body::after{content:"";position:fixed;inset:0;pointer-events:none;z-index:99;
  background:repeating-linear-gradient(0deg,rgba(0,0,0,.18) 0 1px,transparent 1px 3px)}
html body nav{background:linear-gradient(90deg,#0d0820,#05101a);border-bottom:2px solid var(--mg);box-shadow:0 0 18px rgba(255,42,109,.45)}
html body nav a{background:transparent;color:var(--cy);border:1px solid rgba(0,240,255,.35);border-radius:0;text-transform:uppercase;
  letter-spacing:.08em;font-size:13px;clip-path:polygon(0 0,calc(100% - 8px) 0,100% 8px,100% 100%,8px 100%,0 calc(100% - 8px))}
html body nav a:hover{background:rgba(0,240,255,.12);color:#fff;text-shadow:0 0 8px var(--cy)}
html body h1{font-family:Orbitron,'Share Tech Mono',monospace;font-weight:800;text-transform:uppercase;letter-spacing:.06em;color:var(--cy);
  text-shadow:2px 0 var(--mg),-2px 0 rgba(0,240,255,.6),0 0 14px rgba(0,240,255,.55);animation:flick 6s infinite}
html body h2,html body h2.sec{font-family:Orbitron,monospace;color:var(--yl);text-shadow:0 0 8px rgba(252,238,10,.45);letter-spacing:.1em}
html body h2.sec::before{content:"// ";color:var(--mg)}
@keyframes flick{0%,92%,100%{opacity:1}93%{opacity:.55}94%{opacity:1}96%{opacity:.75}}
@media (prefers-reduced-motion:reduce){html body h1{animation:none}}
html body a{color:var(--cy)}html body a:hover{color:#fff;text-shadow:0 0 6px var(--cy)}
html body .m{color:var(--dim)}
html body .card,html body .it,html body .col,html body .t,html body .s{background:var(--panel);border:1px solid rgba(0,240,255,.28);border-radius:0;
  box-shadow:0 0 0 1px rgba(255,42,109,.08) inset,0 0 16px rgba(0,240,255,.08);
  clip-path:polygon(0 0,calc(100% - 14px) 0,100% 14px,100% 100%,14px 100%,0 calc(100% - 14px))}
html body .t:hover,html body .it:hover{border-color:var(--mg);box-shadow:0 0 18px rgba(255,42,109,.3)}
html body .t b,html body .it .t{color:#fff}
html body .s{background:linear-gradient(135deg,rgba(255,42,109,.14),rgba(0,240,255,.06));border-color:rgba(255,42,109,.45)}
html body .s .n{font-family:Orbitron,monospace;color:var(--yl);text-shadow:0 0 10px rgba(252,238,10,.6)}
html body .s .l{color:var(--cy);text-transform:uppercase;letter-spacing:.08em}
html body input,html body textarea,html body select{background:#05040b;border:1px solid rgba(0,240,255,.4);border-radius:0;color:#e6f7ff;
  font-family:'Share Tech Mono',monospace;caret-color:var(--mg)}
html body input:focus,html body textarea:focus,html body select:focus{outline:none;border-color:var(--mg);box-shadow:0 0 10px rgba(255,42,109,.5)}
html body button{background:transparent;color:var(--cy);border:1px solid var(--cy);border-radius:0;text-transform:uppercase;letter-spacing:.1em;
  font-family:Orbitron,monospace;font-size:13px;box-shadow:0 0 8px rgba(0,240,255,.25) inset;
  clip-path:polygon(0 0,calc(100% - 10px) 0,100% 10px,100% 100%,10px 100%,0 calc(100% - 10px))}
html body button:hover{background:var(--cy);color:#000;box-shadow:0 0 16px var(--cy)}
html body button.d{color:var(--mg);border-color:var(--mg)}html body button.d:hover{background:var(--mg);color:#000}
html body .acts button{background:transparent}
html body button.s,html body .b-skip,html body .b-clear{color:var(--dim);border-color:var(--dim);box-shadow:none}
html body .b-use{color:var(--gn);border-color:var(--gn)}html body .b-use:hover{background:var(--gn);color:#000}
html body .b-later{color:var(--yl);border-color:var(--yl)}html body .b-later:hover{background:var(--yl);color:#000}
html body .tag{background:transparent;border:1px solid rgba(255,42,109,.6);color:#ffb3c9;border-radius:0}
html body .pills a{background:transparent;border:1px solid rgba(0,240,255,.3);border-radius:0}
html body .pills a.on{background:var(--mg);color:#000;border-color:var(--mg);box-shadow:0 0 12px rgba(255,42,109,.6)}
html body table.k td,html body table.k th{border-bottom:1px dashed rgba(0,240,255,.18)}html body table.k th{color:var(--mg);text-transform:uppercase;font-size:12px}
html body .up{color:var(--gn);text-shadow:0 0 6px rgba(57,255,20,.6)}html body .dn,html body .over{color:var(--mg)}
html body .dot.up{background:var(--gn);box-shadow:0 0 8px var(--gn)}html body .dot.dn{background:var(--mg);box-shadow:0 0 8px var(--mg)}
html body .bar{background:linear-gradient(90deg,var(--mg),var(--cy));box-shadow:0 0 8px rgba(0,240,255,.5)}
html body .cal div{background:rgba(12,10,28,.85);border-radius:0;border:1px solid rgba(0,240,255,.12)}html body .cal .h{border:0;background:none}
html body .cal .today{outline:1px solid var(--mg);box-shadow:0 0 10px rgba(255,42,109,.5)}
html body pre{color:var(--gn);text-shadow:0 0 4px rgba(57,255,20,.35)}
html body main::after{content:"> SYS.ONLINE // HAL9000 NETRUNNER NODE";display:block;margin:28px 0 8px;color:var(--dim);font-size:11px;letter-spacing:.2em;opacity:.7}
::selection{background:var(--mg);color:#000}
</style>"""


def current(db):
    if time.time() - _cache["t"] > 30:
        try:
            with db() as c:
                r = c.execute("select value from settings where key='theme'").fetchone()
                if not r:
                    c.execute("insert into settings(key,value) values('theme','cyberpunk') on conflict do nothing")
            _cache["v"] = (r["value"] if r else "cyberpunk").strip().lower()
        except Exception:
            pass
        _cache["t"] = time.time()
    return _cache["v"]


def css(db):
    return CYBER if current(db) == "cyberpunk" else ""
