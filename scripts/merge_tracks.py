"""Merge spelling variants of the same track and count plays.

Input:  tracks.csv, episode_dates.csv
Output: tracks.csv (adds song_id, version_id), songs.csv, versions.csv, merge_report.txt

song    = artist + title          (e.g. OceanLab - Satellite)
version = song + remix            (e.g. OceanLab - Satellite [Original Mix])
"""
import csv
import re
import unicodedata
from collections import Counter, defaultdict

from rapidfuzz import fuzz

rows = list(csv.DictReader(open("tracks.csv")))
dates = {int(r["episode"]): r["air_date"] for r in csv.DictReader(open("episode_dates.csv"))}


def base(s):
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    s = s.replace("&", " and ").replace("+", " and ")
    s = re.sub(r"[’'`´]", "", s)
    return s


def norm_artist(a):
    s = base(a)
    s = re.sub(r"^\s*\d{1,2}\s*[.)-]?\s+", "", s)
    s = re.split(r"\bpres(?:ents)?\b\.?", s)[-1]          # "Above & Beyond pres. OceanLab" -> OceanLab
    s = re.split(r"\b(?:feat|featuring|ft)\b\.?", s)[0]   # drop featured vocalists
    s = re.sub(r"\b(feat|featuring|ft|pres|presents|vs|versus|with|meets|and|x)\b\.?", " ", s)
    s = re.sub(r"\bthe\b", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(sorted(s.split()))  # word order doesn't matter: "Tab & Super8" = "Super8 & Tab"


def norm_title(t):
    s = base(t)
    s = re.sub(r"\((feat|ft)[^)]*\)|\b(feat|ft)\.? .*$", " ", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return s.strip()


def norm_mix(m):
    s = base(m)
    s = re.sub(r"[^a-z0-9]+", " ", s).strip()
    s = re.sub(r"\b(club|extended|vocal|radio)?\s*(original|orginal)\s*(club|extended|vocal)?\s*mix\b", "original mix", s)
    s = re.sub(r"\bremix\b", "mix", s)
    return s or "original mix"


JUNK = re.compile(r"^(unknown|id|n a|tba|intro|outro|trance around the world)$")

# 1. exact match after normalising
for r in rows:
    r["_a"], r["_t"], r["_m"] = norm_artist(r["artist"]), norm_title(r["title"]), norm_mix(r["mix"])

# 2. fuzzy: within the same title, merge artist spellings that are near-identical
by_title = defaultdict(Counter)
for r in rows:
    if r["_t"]:
        by_title[r["_t"]][r["_a"]] += 1
artist_alias = {}
merges = []
for title, artists in by_title.items():
    ranked = [a for a, _ in artists.most_common()]
    for i, a in enumerate(ranked):
        if a in artist_alias:
            continue
        for b in ranked[i + 1:]:
            if b not in artist_alias and fuzz.token_set_ratio(a, b) >= 90:
                artist_alias[(title, b)] = a
                merges.append(f"{title!r}: {b!r} -> {a!r}")
for r in rows:
    r["_a"] = artist_alias.get((r["_t"], r["_a"]), r["_a"])

# 3. ids, with the most common original spelling as the display name
songs, versions = defaultdict(list), defaultdict(list)
for r in rows:
    if (not r["_t"] and not r["_a"]) or JUNK.match(r["_t"]) or JUNK.match(r["_a"]) or r["_t"] in ("intro", "id"):
        r["song_id"] = r["version_id"] = ""
        continue
    sk, vk = (r["_a"], r["_t"]), (r["_a"], r["_t"], r["_m"])
    songs[sk].append(r)
    versions[vk].append(r)

song_ids = {k: f"s{i:05d}" for i, k in enumerate(sorted(songs, key=lambda k: -len(songs[k])))}
version_ids = {k: f"v{i:05d}" for i, k in enumerate(sorted(versions, key=lambda k: -len(versions[k])))}


def summary(group):
    eps = sorted({int(r["episode"]) for r in group})
    first = Counter(r["artist"] for r in group).most_common(1)[0][0]
    return {
        "artist": first,
        "title": Counter(r["title"] for r in group).most_common(1)[0][0],
        "plays": len(eps),
        "first_episode": eps[0], "first_date": dates.get(eps[0], ""),
        "last_episode": eps[-1], "last_date": dates.get(eps[-1], ""),
        "record_of_the_week": int(any(r["tag"] == "Record of the Week" for r in group)),
        "episodes": " ".join(map(str, eps)),
    }


with open("songs.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["song_id", "artist", "title", "plays", "versions", "first_episode", "first_date",
                "last_episode", "last_date", "record_of_the_week", "episodes"])
    for k, sid in sorted(song_ids.items(), key=lambda x: x[1]):
        s = summary(songs[k])
        nv = len({r["_m"] for r in songs[k]})
        w.writerow([sid, s["artist"], s["title"], s["plays"], nv, s["first_episode"], s["first_date"],
                    s["last_episode"], s["last_date"], s["record_of_the_week"], s["episodes"]])

with open("versions.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["version_id", "song_id", "artist", "title", "mix", "label", "plays",
                "first_episode", "first_date", "last_episode", "episodes"])
    for k, vid in sorted(version_ids.items(), key=lambda x: x[1]):
        g = versions[k]
        s = summary(g)
        mix = Counter(r["mix"] for r in g).most_common(1)[0][0]
        label = Counter(r["label"] for r in g if r["label"]).most_common(1)
        w.writerow([vid, song_ids[k[:2]], s["artist"], s["title"], mix, label[0][0] if label else "",
                    s["plays"], s["first_episode"], s["first_date"], s["last_episode"], s["episodes"]])

for r in rows:
    if r.get("song_id") is None:
        r["song_id"] = song_ids[(r["_a"], r["_t"])]
        r["version_id"] = version_ids[(r["_a"], r["_t"], r["_m"])]
fields = [k for k in rows[0] if not k.startswith("_")]
with open("tracks.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
    w.writeheader()
    w.writerows(rows)

raw = len({(r["artist"].lower(), r["title"].lower(), r["mix"].lower()) for r in rows})
top = sorted(songs, key=lambda k: -len({r["episode"] for r in songs[k]}))[:20]
report = [
    f"track plays: {len(rows)}",
    f"distinct as written: {raw}",
    f"distinct versions after merging: {len(versions)}",
    f"distinct songs after merging: {len(songs)}",
    f"fuzzy artist merges: {len(merges)}",
    "",
    "most played songs:",
] + [f"  {summary(songs[k])['plays']:>3}  {summary(songs[k])['artist']} - {summary(songs[k])['title']}" for k in top] + [
    "", "fuzzy merges (check):"] + merges
open("merge_report.txt", "w").write("\n".join(report) + "\n")
print("\n".join(report[:28]))
