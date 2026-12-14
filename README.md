# SEO and YouTube stack on hal9000

Self-hosted research stack running in the OMV compose group `searxng` on hal9000. No passwords or keys are stored in this repo.

The full stack file is `compose.searxng.yml` (secrets replaced with `<redacted>`). `command-center/` and `command-center-ts/` have their own compose files.

## Services
| Tool | Port | Purpose |
|---|---|---|
| Uptime Kuma | 3011 | Container up/down monitoring |
| Umami | 3012 | Private site analytics (TheHeiserTeam.com) |
| SerpBear | 3013 | Keyword rank tracking |
| Miniflux | 3014 | RSS reader with keyword filters (database `miniflux` in Postgres) |
| Glance | 3015 | Daily dashboard (config in seo-youtube/glance/config/glance.yml) |
| SEOnaut | 3016 | Site audit crawler (own MySQL 8.4 container `seonaut-db`) |
| SearXNG, Crawl4AI, n8n, Changedetection | see Portainer | Search, page reading, workflows, page-change watching |
| Postgres 17 | none open | Databases `seo` and `umami`, nightly backup (14 daily, 4 weekly, 3 monthly) |
| seo-tools | none | python:3.13-slim with trendspyg, yt-dlp, deno, psycopg2-binary |

## Pinned image versions (2026-12-08)
- n8n 3.4.5, Changedetection 0.71.1, SearXNG 2026.12.6, Uptime Kuma 1.23.17
- Others pinned by digest in the compose file (Crawl4AI, Umami, SerpBear)

## Decisions
- Runs on hal9000 as a Docker build.
- Postgres, not SQLite.
- Keep all browser extensions (vidIQ, TubeBuddy, SEOquake, Detailed SEO, Keywords Everywhere).

## Data
`schema.sql` creates the `research` schema in the `seo` database (user `seo`):
`docker exec -i postgres psql -U seo -d seo < schema.sql`

## Scripts (scripts/, copy to seo-youtube/out/scripts on hal9000)
- `sites.json`: the sites you manage and their seed topics. Edit this to add a site.
- `discover.py [site]`: Google Trends suggestions per seed, plus today's US trending news, into `research.topics` and `research.discovery_items`.
- `enrich.py`: fetches page titles and descriptions for new items (20 per run, 3 tries).
- `score.py`: simple relevance score (a story scores high only when it matches a whole seed phrase).
- `audit.py <site>`: checks titles, meta descriptions, h1, canonical, noindex and image alt text; writes `research.audit_runs` and `audit_findings`. Sites that block bots (BoldTrail/kvCORE sites return 403) can't be audited from the server.
- `daily.sh`: runs discover, enrich and score; scheduled daily at 05:15 as an OMV task.
- `n8n/changedetection-router.json`: n8n workflow that receives Changedetection alerts at `/webhook/seo-change-event` and stores them in `research.change_events`. Add `json://n8n:5678/webhook/seo-change-event` as a notification URL in Changedetection.

## Still to do
1. YouTube Data API key and Search Console access, then n8n workflows (daily discovery intake, bounded enrichment queue, scoring and review, Changedetection event router, weekly technical audit).
2. Uptime Kuma account and monitors.
3. Umami: change default login, add TheHeiserTeam.com.
4. SerpBear scraper API key.
5. Watch hal9000 swap (was full).

`guide.html` is the how-to page bookmarked in the hal9000 browser.

## Not installed
DispatchSEO: needs Search Console and a GitHub repo it can open content pull requests against, which a vendor-hosted BoldTrail site can't use. Revisit once Search Console is connected.

## Installing this for someone else (own accounts, own names)
This stack was built for one owner's server. Nothing secret is in the repo; every account below is the new owner's own, created by them (never by Claude on their behalf):
- **Server names/hosts:** replace the original owner's hostnames, LAN address and site list (`scripts/sites.json`, `compose.searxng.yml`, `glance/`) with your own; use your own Tailscale machine names.
- **Secrets** (`<redacted>` in `compose.searxng.yml`): generate your own database passwords, n8n encryption key and webhook secrets on the server; keep them in a root-only file, not in chat or git.
- **Accounts you may need:** Google Cloud project with a **YouTube Data API key** and **Search Console** access (for your own sites); a **SerpBear scraper** service key (optional); **Umami** and **Uptime Kuma** admin accounts (created at first start: choose your own passwords); **Ahrefs** (optional, for the weekly reader in the ops connector repo, `tools/ahrefs-reader`).
- The ops connector (`hal9000-ops-connector`, see its `INSTALL_WITH_CLAUDE.md`) is the easiest way to let Claude do the install, with every changing step approved on your phone.
