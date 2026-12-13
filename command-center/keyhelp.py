from html import escape as e

# (title, get-it link, where it goes, steps)
KEYS = [
 ("YouTube Data API key", "https://console.cloud.google.com/apis/credentials", "Saving or changing it here also updates the key file the daily job reads.",
  ["Open the YouTube Data API v3 page (console.cloud.google.com/apis/library/youtube.googleapis.com) and tap Enable. Pick or create a project first if asked.",
   "Open Credentials, tap Create credentials, then API key.",
   "Paste it in the box here and tap Save.",
   "Free limit: 10,000 units a day, and only 100 searches a day."]),
 ("Google Search Console access", "https://search.google.com/search-console", "Needed for real search data and scoring. Paste the verification tag or note here.",
  ["Open Search Console and tap Add property for each site.",
   "Verify it with a DNS TXT record or an HTML tag. TheHeiserTeam.com is a BoldTrail site, so ask the vendor to add the tag if you can't.",
   "Once verified, tell Claude which sites are done so it can set up the data pull."]),
 ("Search Console robot key (JSON)", "https://console.cloud.google.com/iam-admin/serviceaccounts", "One robot account reads Search Console for every business. Claude moves it to the server's secrets file.",
  ["In Google Cloud (same project as the YouTube key): APIs & Services, Library, enable Google Search Console API.",
   "IAM & Admin, Service accounts, Create service account, name it seo-center, Done.",
   "Open it, Keys tab, Add key, Create new key, JSON. A file downloads.",
   "This box takes the file's text, not the file itself. Open the downloaded .json file in a text app (Notepad on Windows, TextEdit on Mac, or any text app on a phone).",
   "Select all and copy. It starts with {\"type\": \"service_account\" and ends with }. Paste it all here (it squashes onto one line; that's fine) and Save.",
   "Then delete the downloaded file.",
   "Copy the robot's email (ends in iam.gserviceaccount.com). In Search Console, for each site: Settings, Users and permissions, Add user, paste it, Restricted.",
   "Tell Claude it's saved."]),
 ("Serper API key (for SerpBear)", "https://serper.dev", "Saving it here also sets it in SerpBear for you (scraper: Serper.dev). No need to paste it twice.",
  ["Sign up at serper.dev with Google or email.",
   "The free plan gives 2,500 one-time searches. No card needed.",
   "Open the dashboard and copy the API key.",
   "Paste it here and tap Save. The Command Center logs in to SerpBear and sets it there too."]),
 ("Brave Search API key", "https://brave.com/search/api/", "Lets SearXNG get Brave results through the official API, with no bot checks.",
  ["Open brave.com/search/api and tap Get started. Sign up with email.",
   "Pick the free plan (it may ask for a card even for free; you can stop if you don't want that).",
   "Open API Keys in the dashboard, add a key, and copy it.",
   "Paste it here and tap Save, then tell Claude. Claude moves it into SearXNG for you."]),
 ("Bing Webmaster Tools API key", "https://www.bing.com/webmasters", "Free backlink and search data for your sites.",
  ["Sign in with a Microsoft account.",
   "Tap Import and bring in your sites from Google Search Console, or add each site by hand.",
   "For the API key: Settings, then API access, then Generate."]),
 ("Ahrefs Webmaster Tools login", "https://ahrefs.com/webmaster-tools", "Free backlink list and site audit for sites you own. No API key on the free plan.",
  ["Sign up for the free Webmaster Tools plan.",
   "Add each site and verify it (DNS, HTML tag, or Search Console link).",
   "Data shows after the first crawl. Paste your password here if you want it kept."]),
 ("Miniflux API key", "https://hal9000-admin.YOUR-TAILNET.ts.net:3014/settings", "Lets Claude read your feeds. Optional.",
  ["Open Miniflux and sign in.",
   "Go to Settings, then API Keys, then Create a new API key.",
   "Name it Claude and paste the key here."]),
 ("Uptime Kuma API key", "https://hal9000-admin.YOUR-TAILNET.ts.net:3011/settings/api-keys", "Lets Claude read monitor status. Optional.",
  ["Open Uptime Kuma and sign in.",
   "Go to Settings, then API Keys, then Add API Key.",
   "Name it Claude and paste the key here."]),
 ("Crawl4AI token", "https://hal9000-admin.YOUR-TAILNET.ts.net:11235", "Fixes the 401 error. Nothing to sign up for.",
  ["Crawl4AI needs a token you make up yourself.",
   "Ask Claude to generate one and set it in the searxng compose file. It is stored on the server, never printed.",
   "Then paste it here so you can reveal it later."]),
]

TOG = "var s=this.parentNode.querySelector('.st');s.hidden=!s.hidden"

def titles():
    return [k[0] for k in KEYS]

def catalog_html(saved):
    """saved: dict of title -> secrets id"""
    out = "<h2>Keys you need</h2><p class=m>Paste each key in its box and tap Save. Once saved you can change or reveal it. Tap ? for steps, or the link to get it.</p>"
    for t, link, where, steps in KEYS:
        li = "".join("<li>%s</li>" % e(s) for s in steps)
        sid = saved.get(t)
        ok = "<span style='color:#4c8'> &#10003; saved</span>" if sid else ""
        ph = "Paste a new key to replace the saved one" if sid else "Paste here"
        btn = "Change key" if sid else "Save"
        rev = ("<form method=post action=/keys/%d/reveal><button class=s>Reveal saved key</button></form>" % sid) if sid else ""
        out += ("<div class=card><b>%s</b>%s <a href='%s' target=_blank rel=noopener>get it &#8599;</a> "
                "<button type=button onclick=\"%s\" style='width:28px;height:28px;padding:0;border-radius:50%%;display:inline-block;margin:0 0 0 6px'>?</button>"
                "<form method=post action=/keys/quick><input type=hidden name=name value='%s'>"
                "<input type=password name=secret autocomplete=off placeholder='%s' required><button>%s</button></form>%s"
                "<div class=st hidden><div class=m style='margin:6px 0'>%s</div><ol>%s</ol></div></div>") % (e(t), ok, e(link), TOG, e(t), ph, btn, rev, e(where), li)
    return out
