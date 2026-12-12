#!/bin/sh
# Daily SEO research pipeline: intake, enrich, score. Log in out/daily.log
P=$(cat /portainer/Files/AppData/Config/seo-youtube/secrets/pg_password)
echo "== $(date -Is)"
docker exec -e PGPASSWORD="$P" -e YT_API_KEY="$(cat /portainer/Files/AppData/Config/seo-youtube/secrets/youtube-api-key.txt)" -e YT_MAX_SEARCHES=10 seo-tools sh -c 'python3 /out/scripts/discover.py && python3 /out/scripts/youtube.py && python3 /out/scripts/enrich.py && python3 /out/scripts/score.py'
sh /portainer/Files/AppData/Config/seo-youtube/out/scripts/summary.sh
