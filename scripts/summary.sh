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
  R=$(q "select status||' at '||to_char(started at time zone 'America/Phoenix','HH24:MI') from cc.runs where name='Daily research' and started > now()-interval '20 hours' order by started desc limit 1")
  if [ -n "$R" ]; then
    echo "  Daily research: $R"
    q "select output from cc.runs where name='Daily research' order by started desc limit 1" | grep -E '^(new topics|youtube|ytchannels|ytsuggest|rumble|enriched|scored|-- )' | sed 's/^/  /'
  else
    tail -n 4 "$D/daily.log" | sed 's/^/  /'
  fi
  echo
  echo "New items in the last 20 hours, by source"
  q "select '  '||kind||': '||count(*) from research.discovery_items where discovered_at > now()-interval '20 hours' group by kind order by 1"
  echo
  echo "Top new YouTube videos (by views)"
  q "select '  '||(raw->>'views')||' views | '||title||E'\n    '||url from research.discovery_items where kind='youtube' and discovered_at > now()-interval '20 hours' order by (raw->>'views')::bigint desc limit 5"
  echo
  echo "Your channels (views in the last day)"
  q "select '  '||c.title||': '||coalesce(sum(v.views-s.views),0)||' new views, '||c.subs||' subscribers/followers' from research.yt_channels c left join research.yt_channel_videos v on v.channel_id=c.channel_id left join research.yt_video_snapshots s on s.video_id=v.video_id and s.day=current_date-1 where c.role='own' group by c.title,c.subs" 2>/dev/null | grep -v ERROR
  echo
  echo "Totals"
  q "select '  topics: '||(select count(*) from research.topics)||', items: '||(select count(*) from research.discovery_items)||', change events: '||(select count(*) from research.change_events)"
  echo
  echo "Open the status page: https://seo-center.YOUR-TAILNET.ts.net/status"
} | sendmail -t
