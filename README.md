# 🎧 TATW Time Machine

**▶️ Live site: [raz1470.github.io/tatw-time-machine](https://raz1470.github.io/tatw-time-machine/)**

Replay Above & Beyond's *Trance Around The World* (2004–2012), week by week. Pick a year and hear the episode that aired this same week, with its full tracklist.

## What's on it

- **This week**: choose a year from 2004 to 2012 and play that week's episode, or pick any episode from that year.
- **Tap a time to jump**: most tracklists have start times, so you can skip straight to any track.
- **Every track**: all 4,700+ songs ever played on the show, with play counts, first and last plays, and Records of the Week.
- **Guest mixes**: every hour-two guest DJ and their episodes.
- **About**: the story of Above & Beyond and the show, the archive in numbers, and my favourites.
- Every episode has its own link, e.g. [`#ep-324`](https://raz1470.github.io/tatw-time-machine/#ep-324).
- Hearts are saved in your browser only (no accounts yet).

The site is plain HTML, CSS and JavaScript in `docs/`, published with GitHub Pages. Videos are fan uploads on YouTube; tracklists come from their descriptions, and track times and air dates from the cue sheets shared on [CueNation](https://cuenation.com/?page=cues&folder=tatw).

## Run it locally

The YouTube player needs the page to be served over http, not opened as a file:

```bash
cd docs
python3 -m http.server 8000
```

Then open http://localhost:8000.

## Rebuilding the data

From the `data/` folder:

```bash
python3 ../scripts/build_episodes.py              # episodes.csv / episodes.json from videos_raw.tsv
python3 ../scripts/parse_descriptions.py          # tracks, guests, air dates from tatw-descriptions.json
python3 ../scripts/merge_cues.py tatw-cues.json   # track times, air dates, guests from CueNation
python3 ../scripts/merge_tracks.py                # songs.csv, versions.csv (needs: pip install rapidfuzz)
python3 ../scripts/build_site_data.py ../docs/data
```

`videos_raw.tsv` is the list of YouTube uploads per episode; add a row there to fill a gap.

---

*Unofficial fan project by Ryan OSullivan. Trance Around The World is Above & Beyond's radio show.*
