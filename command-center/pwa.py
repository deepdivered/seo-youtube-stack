"""Installable app (PWA): manifest, icons drawn in code (no image files), and a tiny service worker.
These paths are open without login because browsers fetch them without the session cookie."""
import json, math, struct, zlib
from functools import lru_cache
from fastapi import Response

PUBLIC = ("/manifest.webmanifest", "/icon-192.png", "/icon-512.png", "/apple-touch-icon.png", "/sw.js")
BG, CYAN, MAG = (10, 10, 18), (0, 240, 255), (255, 42, 109)
HEAD = ("<link rel=manifest href=/manifest.webmanifest><meta name=theme-color content='#0a0a12'>"
        "<link rel=icon type=image/png href=/icon-192.png><link rel=apple-touch-icon href=/apple-touch-icon.png>"
        "<meta name=apple-mobile-web-app-capable content=yes><meta name=mobile-web-app-capable content=yes>"
        "<meta name=apple-mobile-web-app-status-bar-style content=black-translucent><meta name=apple-mobile-web-app-title content='SEO Center'>"
        "<script>if('serviceWorker' in navigator)navigator.serviceWorker.register('/sw.js')</script>")


def _png(w, h, px):
    raw = b"".join(b"\x00" + bytes(px[y * w * 3:(y + 1) * w * 3]) for y in range(h))
    ch = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + ch(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + ch(b"IDAT", zlib.compress(raw, 9)) + ch(b"IEND", b"")


@lru_cache(maxsize=4)
def icon(n):
    """Neon radar: cyan ring, a sweep line and a magenta blip on near-black. Full-bleed, so it works as a maskable icon."""
    px = bytearray(n * n * 3)
    c = n / 2
    r_out, r_in, sweep = n * 0.34, n * 0.30, -math.pi / 4
    bx, by, br = c + n * 0.12, c - n * 0.10, n * 0.055
    for y in range(n):
        for x in range(n):
            dx, dy = x + 0.5 - c, y + 0.5 - c
            d = math.hypot(dx, dy)
            col = BG
            # faint inner ring
            if abs(d - n * 0.17) < n * 0.008:
                col = tuple(int(BG[i] + (CYAN[i] - BG[i]) * 0.35) for i in range(3))
            # sweep line
            ang = math.atan2(dy, dx)
            if d < r_in and abs(math.sin(ang - sweep)) * d < n * 0.012 and math.cos(ang - sweep) > 0:
                col = CYAN
            # main ring
            if r_in <= d <= r_out:
                col = CYAN
            if math.hypot(x + 0.5 - bx, y + 0.5 - by) <= br:
                col = MAG
            i = (y * n + x) * 3
            px[i:i + 3] = bytes(col)
    return _png(n, n, px)


MANIFEST = {
    "name": "SEO Command Center", "short_name": "SEO Center", "start_url": "/", "scope": "/", "display": "standalone",
    "background_color": "#0a0a12", "theme_color": "#0a0a12",
    "icons": [{"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
              {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}],
    "shortcuts": [{"name": "Ideas", "url": "/ideas"}, {"name": "Pipeline", "url": "/pipeline"}, {"name": "Growth", "url": "/growth"}],
}
SW = """// Network only: pages are always live data. Offline shows a short note instead of the browser error.
self.addEventListener('install', e => self.skipWaiting());
self.addEventListener('activate', e => self.clients.claim());
self.addEventListener('fetch', e => {
  if (e.request.mode !== 'navigate') return;
  e.respondWith(fetch(e.request).catch(() => new Response(
    '<meta name=viewport content="width=device-width"><body style="background:#0a0a12;color:#00f0ff;font-family:sans-serif;padding:2em">' +
    '<h2>Offline</h2><p>The Command Center needs Tailscale. Turn it on and try again.</p>', {headers: {'Content-Type': 'text/html'}})));
});
"""


def register(app):
    @app.get("/manifest.webmanifest")
    def manifest():
        return Response(json.dumps(MANIFEST), media_type="application/manifest+json")

    @app.get("/icon-192.png")
    def i192():
        return Response(icon(192), media_type="image/png", headers={"Cache-Control": "max-age=86400"})

    @app.get("/icon-512.png")
    def i512():
        return Response(icon(512), media_type="image/png", headers={"Cache-Control": "max-age=86400"})

    @app.get("/apple-touch-icon.png")
    def apple():
        return Response(icon(180), media_type="image/png", headers={"Cache-Control": "max-age=86400"})

    @app.get("/sw.js")
    def sw():
        return Response(SW, media_type="application/javascript", headers={"Cache-Control": "no-cache"})
