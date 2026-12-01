# TATW Time Machine

Replay Above & Beyond's *Trance Around The World* (2004–2012) week by week.

- **This week**: pick a year and play the episode that aired this week that year, with its tracklist.
- **Every track**: all songs ever played, with play counts, first and last plays, and Records of the Week.
- **Guest mixes**: every hour-two guest DJ and their episodes.
- Any episode has its own link: `#ep-142`.
- Hearts are saved in your browser only (no accounts yet).

## Run it locally

The YouTube player needs the page to be served over http, not opened as a file:

```bash
cd ~/Development/tatw-time-machine/docs
python3 -m http.server 8000
```

Then open http://localhost:8000.

## Put it online

The website lives in `docs/` (the folder name GitHub Pages looks for). It's a static site (HTML, CSS, JS and two JSON files), so any static host works:

- **GitHub Pages**: push this repo to GitHub, then Settings → Pages → Deploy from a branch → `main`, folder `/docs`.
  The site appears at `https://<your-username>.github.io/tatw-time-machine/`.
- **Netlify / Cloudflare Pages**: drag the `docs/` folder onto their dashboard.

## Rebuilding the data

From `~/Development/tatw-time-machine/data`, with the scripts in `../scripts`:

```bash
python3 ../scripts/build_episodes.py          # episodes.csv / episodes.json from videos_raw.tsv
python3 ../scripts/parse_descriptions.py      # tracks, guests, air dates from tatw-descriptions.json
python3 ../scripts/merge_tracks.py            # songs.csv, versions.csv (needs: pip install rapidfuzz)
python3 ../scripts/build_site_data.py ../docs/data
```

`videos_raw.tsv` is the list of YouTube uploads per episode; add a row there to fill a gap.
