"""Bundle the CSVs into the two JSON files the website loads.

site/data/episodes.json : one record per episode (all 450)
site/data/songs.json    : one record per song
"""
import csv
import json
import os
import re
import sys
from collections import defaultdict

out = sys.argv[1] if len(sys.argv) > 1 else "site/data"
os.makedirs(out, exist_ok=True)

episodes = {e["episode"]: e for e in json.load(open("episodes.json"))}
dates = {int(r["episode"]): r for r in csv.DictReader(open("episode_dates.csv"))}
guests = {int(r["episode"]): r["guest"] for r in csv.DictReader(open("guests.csv"))}

songs = list(csv.DictReader(open("songs.csv")))
song_index = {s["song_id"]: i for i, s in enumerate(songs)}

tracks = defaultdict(list)
for r in csv.DictReader(open("tracks.csv")):
    if re.fullmatch(r"\s*R\.?O\.?T\.?W\.?\s*", r["label"], re.I):
        r["label"], r["tag"] = "", "Record of the Week"
    tracks[int(r["episode"])].append([
        song_index.get(r["song_id"], -1),  # -1 = intro / ID / unknown
        r["artist"], r["title"], r["mix"], r["label"], r["tag"], int(r["hour"]),
        int(r["start_s"]) if r.get("start_s") else None,  # seconds into the video, from CueNation
    ])

eps = []
for n in range(1, 451):
    e = episodes[n]
    d = dates[n]
    vids = [[v["id"], v["label"] or ""] for v in e["videos"]]
    # Main uploads first, alternates after (the player falls back to them on error)
    vids.sort(key=lambda v: v[1].startswith("alt"))
    eps.append({
        "n": n,
        "d": d["air_date"],
        "est": d["date_source"] == "estimated",
        "v": vids,
        "g": guests.get(n, ""),
        "t": tracks.get(n, []),
    })

song_rows = [[s["artist"], s["title"], int(s["plays"]), int(s["first_episode"]), int(s["last_episode"]),
              int(s["record_of_the_week"])] for s in songs]

json.dump(eps, open(f"{out}/episodes.json", "w"), separators=(",", ":"), ensure_ascii=False)
json.dump(song_rows, open(f"{out}/songs.json", "w"), separators=(",", ":"), ensure_ascii=False)
print("episodes.json", os.path.getsize(f"{out}/episodes.json"), "bytes;",
      "songs.json", os.path.getsize(f"{out}/songs.json"), "bytes")
