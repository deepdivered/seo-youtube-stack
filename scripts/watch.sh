#!/bin/sh
# Tool-down alerts for the SEO stack. Run every 5 minutes as root.
# Emails after 2 failed checks in a row, and again when the tool is back.
# Recipient comes from the config page setting alert_email; sender comes from OMV's mail setup.
D=/portainer/Files/AppData/Config/seo-youtube/out
W=$D/watch
mkdir -p "$W"
TO=$(docker exec postgres psql -U seo -d seo -Atc "select value from cc.settings where key='alert_email'" 2>/dev/null)
[ -z "$TO" ] && exit 0

send() {
  printf 'To: %s\nSubject: %s\n\n%s\n\nStatus page: https://seo-center.YOUR-TAILNET.ts.net/status\n' "$TO" "$1" "$2" | sendmail -t
}

# handle NAME UP(1/0) DETAIL
handle() {
  n=$1; up=$2; d=$3
  if [ "$up" = 1 ]; then
    echo 0 > "$W/$n.fails"
    if [ -f "$W/$n.down" ]; then rm -f "$W/$n.down"; send "Back up: $n" "$n is working again. Checked $(date)."; fi
  else
    f=$(cat "$W/$n.fails" 2>/dev/null || echo 0); f=$((f+1)); echo $f > "$W/$n.fails"
    if [ "$f" -ge 2 ] && [ ! -f "$W/$n.down" ]; then touch "$W/$n.down"; send "DOWN: $n" "$n is not answering ($d). Failed $f checks in a row. Checked $(date)."; fi
  fi
}

for item in searxng:8087 n8n:5678 changedetection:5010 uptime-kuma:3011 umami:3012 serpbear:3013 miniflux:3014 glance:3015 seonaut:3016 command-center:3017; do
  n=${item%%:*}; p=${item##*:}
  code=$(curl -s -o /dev/null -m 8 -w '%{http_code}' "http://YOUR-SERVER-IP:$p/")
  if [ "$code" = 000 ]; then handle "$n" 0 "port $p"; else handle "$n" 1 ""; fi
done

if docker exec postgres pg_isready -q 2>/dev/null; then handle postgres 1 ""; else handle postgres 0 "database"; fi
[ "$(docker inspect -f "{{.State.Health.Status}}" crawl4ai 2>/dev/null)" = healthy ] && handle crawl4ai 1 "" || handle crawl4ai 0 "container not healthy"
