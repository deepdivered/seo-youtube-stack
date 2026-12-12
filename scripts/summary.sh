#!/bin/sh
# Morning summary email for the SEO stack. Runs at the end of daily.sh.
# Recipient comes from the config page setting alert_email; sender comes from OMV's mail setup.
D=/portainer/Files/AppData/Config/seo-youtube/out
q() { docker exec postgres psql -U seo -d seo -At -F ' | ' -c "$1" 2>&1; }
TO=$(q "select value from cc.settings where key='alert_email'")
[ -z "$TO" ] && exit 0
{
  printf 'To: %s\nSubject: SEO morning summary %s\n\n' "$TO" "$(date +%Y-%m-%d)"
  echo "Overnight job"
  tail -n 4 "$D/daily.log" | sed 's/^/  /'
  echo
  echo "New items in the last 20 hours, by source"
  q "select '  '||kind||': '||count(*) from research.discovery_items where discovered_at > now()-interval '20 hours' group by kind order by 1"
  echo
  echo "Top new YouTube videos (by views)"
  q "select '  '||(raw->>'views')||' views | '||title||E'\n    '||url from research.discovery_items where kind='youtube' and discovered_at > now()-interval '20 hours' order by (raw->>'views')::bigint desc limit 5"
  echo
  echo "Totals"
  q "select '  topics: '||(select count(*) from research.topics)||', items: '||(select count(*) from research.discovery_items)||', change events: '||(select count(*) from research.change_events)"
  echo
  echo "Open the status page: https://seo-center.YOUR-TAILNET.ts.net/status"
} | sendmail -t
