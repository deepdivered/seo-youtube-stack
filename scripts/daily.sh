#!/bin/sh
# Daily SEO research pipeline: intake, enrich, score. Run on hal9000 as an OMV scheduled task (05:15).
# Scripts live in /portainer/Files/AppData/Config/seo-youtube/out/scripts (mounted as /out in seo-tools).
P=$(cat /portainer/Files/AppData/Config/seo-youtube/secrets/pg_password)
echo "== $(date -Is)"
docker exec -e PGPASSWORD="$P" seo-tools sh -c 'python3 /out/scripts/discover.py && python3 /out/scripts/enrich.py && python3 /out/scripts/score.py'
