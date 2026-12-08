# SEO and YouTube stack on hal9000

Self-hosted research stack running in the OMV compose group `searxng` on hal9000. No passwords or keys are stored in this repo.

## Services
| Tool | Port | Purpose |
|---|---|---|
| Uptime Kuma | 3011 | Container up/down monitoring |
| Umami | 3012 | Private site analytics (TheHeiserTeam.com) |
| SerpBear | 3013 | Keyword rank tracking |
| SearXNG, Crawl4AI, n8n, Changedetection | see Portainer | Search, page reading, workflows, page-change watching |
| Postgres 17 | none open | Databases `seo` and `umami`, nightly backup (14 daily, 4 weekly, 3 monthly) |
| seo-tools | none | python:3.13-slim with trendspyg, yt-dlp, deno, psycopg2-binary |

## Pinned image versions (2026-12-08)
- n8n 3.4.5, Changedetection 0.71.1, SearXNG 2026.12.6, Uptime Kuma 1.23.17
- Others pinned by digest in the compose file (Crawl4AI, Umami, SerpBear)

## Decisions
- Runs on hal9000, not the parents' laptop.
- Postgres, not SQLite.
- Keep all browser extensions (vidIQ, TubeBuddy, SEOquake, Detailed SEO, Keywords Everywhere).

## Data
`schema.sql` creates the `research` schema in the `seo` database (user `seo`):
`docker exec -i postgres psql -U seo -d seo < schema.sql`

## Still to do
1. YouTube Data API key and Search Console access, then n8n workflows (daily discovery intake, bounded enrichment queue, scoring and review, Changedetection event router, weekly technical audit).
2. Uptime Kuma account and monitors.
3. Umami: change default login, add TheHeiserTeam.com.
4. SerpBear scraper API key.
5. Watch hal9000 swap (was full).

`guide.html` is the how-to page bookmarked in the hal9000 browser.
