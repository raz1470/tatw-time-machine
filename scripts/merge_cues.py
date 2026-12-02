"""Merge CueNation cue sheets into the TATW data.

Input:  tatw-cues.json (list of {n, part, title, tracks: [[seconds, performer, title], ...]})
        tracks.csv, episode_dates.csv, guests.csv
Output: tracks.csv          + start_s column (seconds into the video, where a cue matched)
        episode_dates.csv   dates from CueNation titles replace description/estimated ones
        guests.csv          guests named in CueNation titles fill gaps
        cue_report.txt

Multi-part specials (#301, #350, #400, #450) are split across several videos, so their
cue times are left out for now.
"""
import csv
import json
import re
import sys
from collections import defaultdict

from rapidfuzz import fuzz

cues = json.load(open(sys.argv[1] if len(sys.argv) > 1 else "tatw-cues.json"))
MULTI = {301, 350, 400, 450}
TAGS = {"record of the week": "Record of the Week", "web vote winner": "Web Vote Winner",
        "stuck in the box": "Stuck in the Box", "unsung hero": "Unsung Hero"}
SKIP = re.compile(r"^(trance around the world|tatw).*(intro|talking|outro)|^(intro|talking|outro)$", re.I)
IDJUNK = re.compile(r"^(id\s*id|unknown\s*unknown)$", re.I)


def norm(s):
    s = (s or "").lower().replace("&", " and ")
    s = re.sub(r"\b(feat|ft|pres|vs)\b\.?", " ", s)
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


by_ep = defaultdict(list)
for c in cues:
    by_ep[c["n"]].append(c)

# ---- dates and guests from the cue titles ----
cue_dates, cue_guests = {}, {}
for n, cs in by_ep.items():
    for c in cs:
        m = re.search(r"\((\d{4}-\d{2}-\d{2})\)", c["title"])
        if m and n not in cue_dates:
            cue_dates[n] = m.group(1)
        g = re.search(r"\((?:including\s+)?([^()]+?)\s+Guest\s?mix\)", c["title"], re.I)
        if g and n not in cue_guests:
            cue_guests[n] = g.group(1).strip()

dates = list(csv.DictReader(open("episode_dates.csv")))
changed_dates = 0
for d in dates:
    n = int(d["episode"])
    if n in cue_dates and cue_dates[n] != d["air_date"]:
        changed_dates += 1
    if n in cue_dates:
        d["air_date"], d["date_source"] = cue_dates[n], "cuenation"
# A few cue titles carry a copied or mistyped date (e.g. #323 shares #321's date).
# Any date that isn't between its neighbours falls back to the old date, or a week after the previous one.
from datetime import date as _d, timedelta
before = {int(r["episode"]): r for r in csv.DictReader(open("episode_dates.csv"))}
for _ in range(2):
    for i, d in enumerate(dates):
        prev = dates[i - 1]["air_date"] if i else "0000"
        nxt = dates[i + 1]["air_date"] if i + 1 < len(dates) else "9999"
        if prev < d["air_date"] < nxt or (i + 1 == len(dates) and prev < d["air_date"]):
            continue
        old_d = before[int(d["episode"])]
        if prev < old_d["air_date"] < nxt:
            d["air_date"], d["date_source"] = old_d["air_date"], old_d["date_source"]
        elif prev != "0000":
            guess = (_d.fromisoformat(prev) + timedelta(weeks=1)).isoformat()
            if guess < nxt:
                d["air_date"], d["date_source"] = guess, "estimated"

with open("episode_dates.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["episode", "air_date", "date_source"])
    w.writeheader()
    w.writerows(dates)

guests = {int(r["episode"]): r["guest"] for r in csv.DictReader(open("guests.csv"))}
added_guests = 0
for n, g in cue_guests.items():
    if n not in guests:
        guests[n] = g
        added_guests += 1
with open("guests.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["episode", "guest"])
    for n in sorted(guests):
        w.writerow([n, guests[n]])

# ---- timestamps: match cue tracks to our tracklist, keeping order ----
rows = list(csv.DictReader(open("tracks.csv")))
fields = list(rows[0].keys())
if "start_s" not in fields:
    fields.append("start_s")
ours = defaultdict(list)
for r in rows:
    r["start_s"] = ""
    ours[int(r["episode"])].append(r)

timed_eps, timed_tracks, filled_eps = 0, 0, 0
new_rows = []
for n, cs in sorted(by_ep.items()):
    if n in MULTI:
        continue
    cue = max(cs, key=lambda c: len(c["tracks"]))
    ct = [t for t in cue["tracks"] if t[0] is not None and not SKIP.match(norm(t[1] + " " + t[2]))]
    if not ct:
        continue
    mine = ours.get(n, [])
    if not mine:
        # No tracklist in the YouTube description: use the cue sheet's
        filled_eps += 1
        for i, (s, a, t) in enumerate([x for x in ct if not IDJUNK.match(norm(x[1] + " " + x[2]))], 1):
            tag = ""
            m = re.search(r"\s*\[(record of the week|web ?vote winner|stuck in the box|unsung hero)\]", t, re.I)
            if m:
                tag, t = TAGS.get(m.group(1).lower().replace("webvote", "web vote"), m.group(1)), t[: m.start()] + t[m.end():]
            mix = ""
            m = re.search(r"\s*\(([^()]*)\)\s*$", t)
            if m:
                mix, t = m.group(1), t[: m.start()]
            new_rows.append({k: "" for k in fields} | {
                "episode": n, "position": i, "hour": 1 if s < 3600 else 2,
                "artist": a, "title": t.strip(), "mix": mix, "tag": tag, "start_s": s,
            })
        timed_eps += 1
        timed_tracks += len(ct)
        continue
    j, hits = 0, 0
    used = {}  # our row index -> cue index
    for ri, r in enumerate(mine):
        target = norm(r["artist"] + " " + r["title"])
        best, best_k = 0, None
        for k in range(j, min(j + 6, len(ct))):  # look a few tracks ahead only
            sc = fuzz.token_set_ratio(target, norm(ct[k][1] + " " + ct[k][2]))
            if sc > best:
                best, best_k = sc, k
        if best_k is not None and best >= 70:
            r["start_s"] = ct[best_k][0]
            used[ri] = best_k
            j = best_k + 1
            hits += 1
    # Fill gaps by position: unmatched tracks between two matches (e.g. "Unknown - Unknown")
    # take the unmatched cue times in the same gap, when the counts agree.
    anchors = [(-1, -1)] + sorted(used.items()) + [(len(mine), len(ct))]
    for (r0, c0), (r1, c1) in zip(anchors, anchors[1:]):
        gap_r, gap_c = list(range(r0 + 1, r1)), list(range(c0 + 1, c1))
        if gap_r and len(gap_r) == len(gap_c):
            for ri, ci in zip(gap_r, gap_c):
                mine[ri]["start_s"] = ct[ci][0]
                hits += 1
    if hits:
        timed_eps += 1
        timed_tracks += hits

rows += new_rows
rows.sort(key=lambda r: (int(r["episode"]), int(r["position"])))
with open("tracks.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields)
    w.writeheader()
    w.writerows(rows)

report = [
    f"cue sheets: {len(cues)} covering {len(by_ep)} episodes",
    f"air dates from CueNation: {len(cue_dates)} ({changed_dates} differed from before)",
    f"guests added from CueNation: {added_guests}",
    f"episodes with clickable times: {timed_eps}",
    f"tracks with a start time: {timed_tracks}",
    f"tracklists filled from cue sheets: {filled_eps}",
]
open("cue_report.txt", "w").write("\n".join(report) + "\n")
print("\n".join(report))
