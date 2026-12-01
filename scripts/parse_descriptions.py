"""Parse TATW YouTube descriptions into episodes, tracks and guest mixes.

Input:  tatw-descriptions.json  (list of {ep, id, title, status, embed, publish, desc})
Output: tracks.csv, guests.csv, episode_dates.csv, parse_report.txt
"""
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from datetime import datetime

src = sys.argv[1] if len(sys.argv) > 1 else "tatw-descriptions.json"
videos = json.load(open(src))

MONTHS = "january february march april may june july august september october november december".split()
DATE_WORDY = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)?\s*(?:of\s+)?(%s)\s*,?\s*(\d{4})" % "|".join(MONTHS), re.I)
DATE_NUM = re.compile(r"\b(\d{1,2})[./-](\d{1,2})[./-](\d{4})\b")
DATE_ISO = re.compile(r"\b(\d{4})-(\d{2})-(\d{2})\b")
TRACK = re.compile(r"^\s*(?:\[?\d{1,2}:\d{2}(?::\d{2})?\]?\s*)?(\d{1,2})\s*[.)\-:]\s*(.+?)\s*$")
TAGS = {"record of the week": "Record of the Week", "web vote winner": "Web Vote Winner",
        "webvote winner": "Web Vote Winner", "stuck in the box": "Stuck in the Box", "unsung hero": "Unsung Hero"}


def norm_tag(t):
    if not t or re.match(r"^(PERFORMER|TITLE|FILE|track ?list|-+$|above & beyond$)", t.strip(), re.I):
        return ""
    low = re.sub(r"[^a-z ]", "", t.lower()).strip()
    for k, v in TAGS.items():
        if k in low:
            return v
    return "Guest mix" if "guest" in low else t


def cue_to_lines(desc):
    """Turn a CUE sheet (TRACK/PERFORMER/TITLE blocks) into 'N. Artist - Title' lines."""
    if "TRACK 01 AUDIO" not in desc:
        return desc
    out, n, perf = [], 0, None
    for line in desc.splitlines()[3:]:
        m = re.match(r'\s*(PERFORMER|TITLE)\s+"(.*)"', line)
        if not m:
            continue
        if m.group(1) == "PERFORMER":
            perf = m.group(2)
        else:
            n += 1
            out.append(f"{n}. {perf} - {m.group(2)}")
    return "\n".join(desc.splitlines()[:3] + out)
GUEST = re.compile(r"guest\s*-?\s*mix(?:\s*(?:by|from|with|:|-|–))?\s*(.*)|guest\s*[:\-–]\s*(.*)|\[guest\s+([^\]]+)\]|\(([^)]+?)\s+guest\s*mix\)", re.I)


def find_date(text):
    m = DATE_WORDY.search(text)
    if m:
        d, mon, y = m.groups()
        return datetime(int(y), MONTHS.index(mon.lower()) + 1, int(d)).date()
    m = DATE_ISO.search(text)
    if m:
        y, mo, d = map(int, m.groups())
        if 2003 <= y <= 2012:
            return datetime(y, mo, d).date()
    m = DATE_NUM.search(text)
    if m:
        d, mo, y = map(int, m.groups())
        if 2003 <= y <= 2012 and mo <= 12:
            return datetime(y, mo, d).date()
    return None


# Shop links and promo text that some uploaders added after each track
PROMO = re.compile(
    r"\s*[-•·,:]?\s*(?:buy (?:it )?(?:from|on|at) (?:itunes|beatport|amazon)\b.*"
    r"|(?:-\s*)?click (?:here )?to (?:buy|pre-?order|download)\b.*"
    r"|click to pre-?order!?.*|from the forthcoming [^()\[\]]*?(?=\)|$)"
    r"|(?:out now|now out)(?: via| through| on)?\s*(?:www\.)?\S*cdjshop\S*"
    r"|(?:,\s*|-\s*)?free download(?: from \w+)?)\s*$", re.I)


def clean_body(body):
    """Strip timestamps, '#6 -' prefixes and broken dash characters; return (body, tag)."""
    tag = None
    body = re.sub(r"^\s*\[\d{1,2}:\d{2}(?::\d{2})?\]\s*", "", body)
    body = re.sub(r"^\s*#?\d{1,2}\s*[-–.)]\s+", "", body)
    m = re.match(r"^\s*(record of the week|web ?vote winner|stuck in the box|unsung hero)\s*[:\-–]\s*", body, re.I)
    if m:
        tag, body = norm_tag(m.group(1)), body[m.end():]
    body = re.sub(r"\s*(?:\ufffd|--|—)\s*", " - ", body)
    body = PROMO.sub("", body)
    return body.strip(" -•·,"), tag


def parse_track(body):
    """'Artist "Title" [Mix] (Label)' with fallbacks for 'Artist - Title'."""
    label = mix = None
    if body.count('"') == 1:
        body = body + '"' if not re.search(r"[\[(]", body.split('"')[1]) else re.sub(r'"(.*?)(\s*[\[(])', r'"\1"\2', body, count=1)
    m = re.search(r"\(([^()]*)\)\s*$", body)
    if m and '"' not in m.group(1):
        label, body = m.group(1).strip(), body[: m.start()].strip()
    if label and re.search(r"\b(mix|remix|edit|dub|vocal|rework|mashup|bootleg|instrumental)\b", label, re.I):
        mix, label = label, None
    m = re.search(r"\[([^\]]*)\]\s*$", body)
    if m and not mix:
        mix, body = m.group(1).strip(), body[: m.start()].strip()
    elif not mix:
        m = re.search(r"\(([^()]*\b(?:mix|remix|edit|dub|vocal|rework|mashup)\b[^()]*)\)\s*$", body, re.I)
        if m:
            mix, body = m.group(1).strip(), body[: m.start()].strip()
    m = re.match(r'^(.*?)\s*[“"](.+?)[”"]\s*(.*)$', body)
    if m:
        artist, title, rest = m.groups()
        if rest and not mix:
            mix = rest.strip("[]() ") or None
    elif " - " in body or " – " in body:
        artist, title = re.split(r"\s+[-–]\s+", body, maxsplit=1)
    else:
        artist, title = body, ""
    return artist.strip(" -–"), title.strip(), mix, label


def clean_guest(name):
    name = re.sub(r"^[\s:\-–/|\ufffd]+", "", name)
    name = re.sub(r"\[url.*|https?://\S+|//.*$", "", name)
    name = re.sub(r"\((?!guest)[^)]*\)", "", name)
    name = re.sub(r"^(by|from|with)\s+", "", name.strip(" :-–[]()|\ufffd"), flags=re.I)
    name = re.sub(r"trance around the world|live in the studio", "", name, flags=re.I)
    name = re.sub(r"\s+", " ", name).strip(" :-–|\ufffd")
    return name if re.search(r"[A-Za-z]{2}", name) else None


def guest_from_line(line):
    m = re.search(r"guest\s*-?\s*mix", line, re.I)
    if not m:
        m2 = re.search(r"\[guest\s+([^\]]+)\]", line, re.I)
        return clean_guest(m2.group(1)) if m2 else None
    before = line[: m.start()]
    if re.search(r"[\[(][^\])]*$", before):
        return clean_guest(re.split(r"[\[(]", before)[-1])
    after = clean_guest(line[m.end():])
    before = re.sub(r".*?trance around the world\s*\d*", "", before, flags=re.I)
    return after or clean_guest(before)


tracks, guests, dates, report = [], [], [], []
mismatch = set()
by_ep = defaultdict(list)
for v in videos:
    by_ep[v["ep"]].append(v)

for ep in sorted(by_ep):
    vids = by_ep[ep]
    # Prefer the upload whose description has the most numbered tracks
    def n_tracks(v):
        return sum(bool(TRACK.match(l)) for l in cue_to_lines(v["desc"]).splitlines())
    best = max(vids, key=n_tracks)
    date = None
    for v in vids:
        head = "\n".join(v["desc"].splitlines()[:4])
        date = find_date(head) or find_date(v["title"])
        if date:
            break
    dates.append({"episode": ep, "air_date": date.isoformat() if date else "",
                  "date_source": "description" if date else ""})

    pending_tag, guest = None, None
    for v in vids:  # guest names can be in any upload's title
        guest = guest_from_line(v["title"])
        if guest:
            break
    hour = 1
    count = 0
    # Description header naming a different episode = mislabelled upload
    hdr = re.search(r"(?:#|world\s+)(\d{1,3})\b", "\n".join(best["desc"].splitlines()[:2]), re.I)
    if hdr and int(hdr.group(1)) != ep and best["desc"].strip():
        report.append(f"#{ep}: video {best['id']} description is for #{hdr.group(1)}")
        mismatch.add(ep)
    for line in cue_to_lines(best["desc"]).splitlines():
        s = line.strip()
        if not s:
            continue
        m = TRACK.match(s)
        if m and not DATE_WORDY.search(s):
            body, inline_tag = clean_body(m.group(2))
            if not re.search(r"[A-Za-z]{2}", body):
                continue
            count += 1
            artist, title, mix, label = parse_track(body)
            label = PROMO.sub("", label or "").strip(" -:,") or None
            if mix and re.match(r"(?i)(anjuna(beats|deep)\b|from the forthcoming|taken from)", mix):
                lab = re.sub(r"(?i)^.*?from the forthcoming\s*|,?\s*taken from.*$|^.*?\(", "", mix).strip(" ,)]")
                label, mix = label or lab or None, None
            elif mix and re.search(r"(?i)\]\s*\(", mix):
                mix, lab = re.split(r"\]\s*\(", mix, maxsplit=1)
                lab = re.sub(r"(?i)^from the forthcoming\s*", "", lab).strip(" )")
                label = label or lab or None
            if label and re.fullmatch(r"(?i)from the forthcoming.*|free download", label):
                label = None
            if inline_tag:
                pending_tag = inline_tag
            tracks.append({
                "episode": ep, "position": count, "hour": hour,
                "artist": artist, "title": title, "mix": mix or "", "label": label or "",
                "tag": norm_tag(pending_tag) if pending_tag else ("Record of the Week" if re.search(r"record of the week", m.group(2), re.I) else ""), "video_id": best["id"],
            })
            pending_tag = None
            continue
        if count == 0 and (s.lower().startswith("trance around") or find_date(s)):
            continue
        if re.search(r"guest\s*-?\s*mix", s, re.I) and not m:
            name = guest_from_line(s)
            if name:
                guest = guest or name
            hour = 2
            pending_tag = s
            continue
        if len(s) < 60 and not s.startswith("http"):
            pending_tag = s.rstrip(" /")
    if guest:
        guests.append({"episode": ep, "guest": guest})
    if count == 0:
        report.append(f"#{ep}: no numbered tracklist ({best['id']})")

with open("tracks.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(tracks[0]))
    w.writeheader()
    w.writerows(tracks)
with open("guests.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["episode", "guest"])
    w.writeheader()
    w.writerows(guests)
for d in dates:
    if d["episode"] in mismatch:
        d["air_date"], d["date_source"] = "", ""

# Fix typos like "2nd January 2006" in a 2007 episode: dates must keep moving forward
prev = None
for d in dates:
    if not d["air_date"]:
        continue
    cur = datetime.fromisoformat(d["air_date"]).date()
    if prev and cur <= prev:
        bumped = cur.replace(year=cur.year + 1)
        if 0 < (bumped - prev).days <= 60:
            d["air_date"], d["date_source"] = bumped.isoformat(), "description (year corrected)"
            cur = bumped
        else:
            d["date_source"] = "description (out of order, check)"
            report.append(f"#{d['episode']}: date {cur} is not after the previous episode ({prev})")
            continue
    prev = cur

# Fill gaps: count weeks forward from the last known date, but never past the next known one
from datetime import timedelta
known = {d["episode"]: datetime.fromisoformat(d["air_date"]).date()
         for d in dates if d["air_date"] and "check" not in d["date_source"]}
all_eps = range(1, 451)
filled = []
for ep in all_eps:
    if ep in known:
        filled.append({"episode": ep, "air_date": known[ep].isoformat(), "date_source": next(d["date_source"] for d in dates if d["episode"] == ep)})
        continue
    before = max((e for e in known if e < ep), default=None)
    after = min((e for e in known if e > ep), default=None)
    est = known[before] + timedelta(weeks=ep - before) if before else known[after] - timedelta(weeks=after - ep)
    if after and est >= known[after]:
        est = known[after] - timedelta(weeks=after - ep)
    filled.append({"episode": ep, "air_date": est.isoformat(), "date_source": "estimated"})
dates = filled

with open("episode_dates.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=["episode", "air_date", "date_source"])
    w.writeheader()
    w.writerows(dates)

tags = Counter(t["tag"] for t in tracks if t["tag"])
report += [
    f"episodes parsed: {len(by_ep)}",
    f"tracks: {len(tracks)}",
    f"episodes with a date: {sum(1 for d in dates if d['air_date'])}",
    f"episodes with a guest: {len(guests)}",
    "top tags: " + "; ".join(f"{k} ({n})" for k, n in tags.most_common(15)),
]
open("parse_report.txt", "w").write("\n".join(report) + "\n")
print("\n".join(report[-5:]))
