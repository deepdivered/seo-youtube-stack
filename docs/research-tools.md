# SEO and YouTube research tools: all in one

Everything from the earlier research in one place, as of Dec 5, 2026. Part of this is now installed on hal9000; see the status update below. Facts about each tool were checked on Dec 3, 2026.

## Status update, Dec 8, 2026

**Installed on hal9000** (OMV compose group `searxng`): SearXNG, Crawl4AI, n8n, Changedetection, seo-tools (trendspyg, yt-dlp, deno, psycopg2), Postgres 17 with nightly backups, Uptime Kuma (:3011), Umami (:3012), SerpBear (:3013), Miniflux (:3014), Glance (:3015) and SEOnaut (:3016, with its own MySQL). Images are pinned so Watchtower can't update them. Repo: deepdivered/seo-youtube-stack (private, no secrets).

**Not installed:** DispatchSEO (needs Search Console and a GitHub repo for content pull requests), the video editor container.

**Decisions**
- Everything runs on hal9000 as a Docker build.
- Postgres, not SQLite (Manus said SQLite; the other AIs and Claude said Postgres). This replaces the separate MySQL/second-stack idea.
- Keep all browser extensions: vidIQ, TubeBuddy, SEOquake, Detailed SEO, Keywords Everywhere.
- Video editor is not being worked on.

**Manus n8n workflow blueprints (to build):** daily discovery intake, bounded enrichment queue, scoring and review, Changedetection event router, weekly technical audit.

**Still open**
1. YouTube Data API key and Search Console access (you create), then build the n8n workflows.
2. Uptime Kuma account, then monitors.
3. Umami: change the default login, add TheHeiserTeam.com.
4. SerpBear: scraper API key (Serper's free tier fits).
5. Free backlink data: Ahrefs and Bing Webmaster Tools sign-ups.

## The short version

- **Best first setup for SEO:** SearXNG plus Crawl4AI. Claude can then search the web and pull apart competitors' pages for free.
- **Next SEO adds:** SerpBear (rank tracking), SEOnaut (site audit) and Umami (traffic) for theheiserteam.com.
- **Best for picking blog and video topics:** n8n with a free YouTube outlier workflow, plus trendspyg for Google Trends data.
- **Free and already usable:** Google Search Console, Google Trends, YouTube's search suggestions, and yt-dlp.
- **The gap nothing free fills well:** exact keyword search volumes and full backlink lists. Those mostly come from paid tools.

## Container 1: SEO and competitor research

- **SearXNG:** private search engine you host. Sends one search to Google, Bing and others at once. Lets Claude see who ranks for a topic, find competitors and collect questions people ask, with no paid search key. Light on the server.
- **Crawl4AI:** opens web pages like a browser and turns them into clean text. Claude can compare a competitor's top pages against theheiserteam.com and list the gaps. Uses more memory than SearXNG.
- **Changedetection.io:** watches chosen pages and emails you when a competitor changes prices or posts something new. Uses the mail setup that already works on hal9000.
- **SerpBear:** tracks where theheiserteam.com's pages rank on Google. Needs a search service to check rankings; Serper's free 2,500 one-time checks cover roughly a year of light use.
- **SEOnaut:** site audit for broken links, redirects, missing titles and alt text. Needs a second MySQL container.
- **Umami:** shows which pages people land on and where they came from. Own sites only.
- **Also ranked:** LibreCrawl (another site audit, pick it or SEOnaut), sitespeed.io (page speed only), OpenSERP (free Google results scraper, can get blocked) and SerpTrail (rank tracking plus Google's AI answers, limited to 250 free searches a month).
- **Backlinks for free:** Ahrefs Webmaster Tools and Bing Webmaster Tools, both free accounts for theheiserteam.com. OpenSEO is the closest full Ahrefs copy but needs a paid DataForSEO account ($50 minimum).

## Container 2: blog and video topic research

Self-hosting helps less here than for SEO.

1. **n8n with the YouTube outlier workflow:** finds videos on a topic that got at least twice their channel's usual views, which are proven video ideas. n8n can run other research jobs on a schedule too. Catch: bigger app to learn, and YouTube's public feeds have been flaky.
2. **trendspyg:** free Google Trends data, including rising searches and YouTube search interest. Claude can use it directly. Catch: no ready Docker image, so it runs in a small Python container, and Google can slow it down.
3. **YouTube Data API key plus yt-dlp:** Claude pulls titles, views and upload dates from competing channels to see which topics win. The key is free, with 10,000 units and 100 searches a day.
4. **DispatchSEO:** turns Search Console and Google autocomplete into a queue of blog ideas. Catch: young project, needs Postgres and about 1 GB of memory.
5. **Glance:** light daily dashboard of Hacker News, RSS and new uploads from chosen channels. Shows what's new, doesn't rank ideas.
6. **Miniflux:** RSS reader with keyword filters for competitor blogs, Google News and YouTube channels.

**Skip:** Huginn (n8n does it more easily), a local AI model with Open WebUI (Claude already writes the idea lists), and Reddit trend tools (Reddit ended its RSS feeds on Nov 13, 2026 and its free API ends in March 2027).

## Could it all be one container?

Yes, in practice it's one Compose stack: SearXNG, Crawl4AI, n8n and a small Python container for trendspyg and yt-dlp, all behind the HAL 9000 connector so Claude can use them. SerpBear, SEOnaut and Umami each need their own small database, so they're easier as a second stack for theheiserteam.com.

## Claude add-ons you already have

- **Keep:** SEO Audit (works with Search Console), AI SEO, Social Media Skills (YouTube long-form, Shorts, titles, hooks, scripts, thumbnails), Writing with Agents (SEO writer) and WordPress Devkit.
- **Remove as repeats:** Rampstack SEO, Claude Site Audit and Website Quality Checker.
- **Remove as paid:** ViralHunt, and probably Manifold (not confirmed).
- **Not needed for this:** Ad Creative, Small Business, Design and Data.
- You remove plugins yourself in Claude's settings.

## Free YouTube skill packs from others

Read each one before installing, since a skill can run commands.

- **Kapwing's 7 skills for YouTubers:** outliers, script research, packaging, upload details and more. /youtube-script-researcher and /upload-pack add the most and need no paid service. Others need vidIQ or Kapwing credits.
- **claude-youtube:** 14 commands for audits, SEO, scripts, hooks and ideas. Claude Code only, small beta project; live keyword data costs a few cents a command.
- **youtube-marketing-skills:** 21 commands including ranked video ideas, hooks and comment mining. Most setup: Node.js, a Google Cloud project and a sign-in to your channel.

## Editing in DaVinci Resolve with Claude

- Claude can turn a timestamped transcript into a rough-cut edit list, then an FCPXML or EDL timeline you import into Resolve.
- FFmpeg on hal9000 can trim, join, make vertical Shorts and burn in captions. Each command needs your Approve tap.
- A free Whisper container can make transcripts and SRT captions; the SRT imports into free Resolve.
- Controlling Resolve directly now needs the paid Studio version (since 21.1). The DaVinci Resolve MCP connector is the main option and runs on the computer where Resolve is open.

## Suggested order

1. Set up SearXNG and Crawl4AI through OMV's Compose page and have Claude run a first competitor review for theheiserteam.com.
2. Add n8n with the outlier workflow and a trendspyg container for topic ideas.
3. Add SerpBear, SEOnaut and Umami for theheiserteam.com when you want tracking.
4. Sign up for Ahrefs and Bing Webmaster Tools for free backlink data.
