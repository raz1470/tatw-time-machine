"""Build the TATW episode table: episode -> original air date -> YouTube video(s).

Air dates follow the official podcast feed: weekly Fridays from #1 (16 Jan 2004)
to #300 (Thu 8 Oct 2009), #301 the 9-hour special (Fri 9 Oct 2009), then weekly
Fridays again from #302 (23 Oct 2009) to #450 (24 Aug 2012).
"""
import csv
import json
from collections import defaultdict
from datetime import date, timedelta

FIRST = date(2004, 1, 16)


KNOWN = {449: date(2012, 11, 2), 450: date(2012, 11, 10)}  # from press coverage


def air_date(ep: int) -> date:
    if ep in KNOWN:
        return KNOWN[ep]
    if ep <= 299:
        return FIRST + timedelta(weeks=ep - 1)
    if ep == 300:
        return date(2009, 10, 8)
    if ep == 301:
        return date(2009, 10, 9)
    return date(2009, 10, 23) + timedelta(weeks=ep - 302)


videos = defaultdict(list)
with open("videos_raw.tsv", newline="") as f:
    for row in csv.DictReader(f, delimiter="\t"):
        videos[int(row["episode"])].append(row)

episodes = []
for ep in range(1, 451):
    vids = videos.get(ep, [])
    main = [v for v in vids if not v["part"].startswith("alt") or len(vids) == len([x for x in vids if x["part"].startswith("alt")])]
    episodes.append({
        "episode": ep,
        "air_date": air_date(ep).isoformat(),
        "year": air_date(ep).year,
        "status": "ok" if main else "missing",
        "videos": [
            {"id": v["video_id"], "label": v["part"] or None, "duration": v["duration"]}
            for v in vids
        ],
    })

with open("episodes.json", "w") as f:
    json.dump(episodes, f, indent=1)

with open("episodes.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["episode", "air_date", "status", "video_ids", "labels", "durations"])
    for e in episodes:
        w.writerow([
            e["episode"], e["air_date"], e["status"],
            " | ".join(v["id"] for v in e["videos"]),
            " | ".join(v["label"] or "" for v in e["videos"]),
            " | ".join(v["duration"] for v in e["videos"]),
        ])

missing = [e["episode"] for e in episodes if e["status"] == "missing"]
print(f"episodes: {len(episodes)}  with video: {450 - len(missing)}  missing: {len(missing)}")
print("missing 1-400:", [m for m in missing if m <= 400])
print("missing 401-450:", f"{sum(m > 400 for m in missing)} (not in either playlist)")

# Same duration as the previous episode: possibly the same mix uploaded twice
prev = None
for e in episodes:
    d = e["videos"][0]["duration"] if e["videos"] else None
    if prev and d and d == prev[1] and not d.startswith(("1:59", "2:00")):
        print(f"check: #{prev[0]} and #{e['episode']} are both {d}")
    prev = (e["episode"], d)
