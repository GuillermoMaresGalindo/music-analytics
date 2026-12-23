# music-analytics

Two small, reproducible analyses about music:

1. **Catalog:** are songs getting shorter? A random sample of MusicBrainz recordings released from 2015 to 2025.
2. **My listening:** how do I listen to music, and how has it changed? Based on a Spotify data export.

Each analysis writes one JSON file with KPIs, charts, highlights and limitations, ready for a website to display.

## About the data

| | |
|---|---|
| Source | [MusicBrainz](https://musicbrainz.org), an open music encyclopedia edited by volunteers |
| Access | Public [web API](https://musicbrainz.org/doc/MusicBrainz_API), no account needed |
| Downloaded | December 21, 2026 |
| One record | One recording: a specific version of a song, with its length, artists and first release date |
| Used here | A random sample of 14,213 songs first released from 2015 to 2025, after cleaning |

**Check it yourself.** The random seed is in `config.yaml`, so `python main.py catalog` asks MusicBrainz for the same groups of recordings. Any recording can be opened at `musicbrainz.org/recording/<id>`.

**Test files.** `data/sample/` holds generated files used only to run the tests without a network. No published result uses them, and a test fails if one does.

## Results: catalog

From 14,213 songs, after cleaning:

- The median song went from 3:41 in 2015 to 3:24 in 2025.
- Median length fell by about 1.8 seconds per year (95% CI -2.3 to -1.3).
- Songs under 2:30 went from 18.2% to 25.4%.
- The share of collaborations shows no clear trend.

## Results: my listening

Not published yet. The code is ready and waits for a real Spotify export.

## Run it

Requires Python 3.12.

```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python main.py all --sample    # test files, no network or credentials
python -m pytest
```

Sample results go to `output/sample/`. To use real data:

```bash
python main.py catalog         # downloads from MusicBrainz, then analyzes
python main.py listening       # reads data/raw/*.zip
```

- **Catalog:** makes at least 264 requests, no faster than one per second. Responses are saved in `data/raw/`, so an interrupted run continues where it stopped. MusicBrainz changes over time, so a new download may give slightly different numbers.
- **Listening:** request the *Extended streaming history* from Spotify's account privacy page and put the zip in `data/raw/`. Without a zip, the command writes nothing.

Years, sample size and thresholds are in `config.yaml`.

## How it works

```
MusicBrainz API ──> data/raw/ ──┐
                                ├──> DuckDB (sql/) ──> output/*.json
Spotify export  ──> data/raw/ ──┘
```

**Sampling.** MusicBrainz search returns only the first 500 results of a query, and the order of ties changes between requests. Paging through results gave about 25% duplicates. Instead, the collector picks random prefixes of the recording ID and groups them so that each query fits on one page.

**Cleaning.** Videos, duplicates, recordings with no duration, and durations under 30 seconds or over 20 minutes are removed.

**Trends.** Each trend is a linear slope with a 95% bootstrap interval, plus a Mann-Kendall test. It is called clear only if the interval excludes zero and p < 0.05.

**Listening rules.** A skip is a play under 30 seconds. A new session starts after a pause of more than 30 minutes. Podcasts are excluded.

## Privacy

- The real export stays in `data/raw/`, which is not versioned.
- IP address, country, username and user agent are dropped when the file is read.
- Only aggregates are published, with no individual plays or exact dates of listening.
- Tests check these rules on the published JSON files.

## Limitations

- MusicBrainz is edited by a community. The results describe what gets catalogued, not what people listen to most.
- Confidence intervals cover sampling error only, not gaps in the catalog.
- Recordings with no duration went from 8.4% in 2015 to 4.2% in 2025, which could affect the trend.
- The listening analysis is descriptive: it shows habits, not their causes.

This project is not affiliated with MusicBrainz or Spotify.
