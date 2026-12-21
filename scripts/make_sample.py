"""Genera datos sintéticos en data/sample/ con el mismo formato que las fuentes reales.

- catalog/<año>_<offset>.json: respuestas de búsqueda de recordings de MusicBrainz.
- listening/my_spotify_data.zip: Extended Streaming History de Spotify.

Todos los nombres son inventados. Incluye a propósito registros sucios (videos,
duraciones nulas o extremas, duplicados, podcasts) y campos privados falsos, para
probar la limpieza y el descarte.
"""

import json
import random
import uuid
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "data" / "sample"

PAGE_SIZE = 100
PAGES_PER_YEAR = 3

LISTENING_START = datetime(2022, 1, 1)
LISTENING_END = datetime(2025, 12, 31)
UTC_OFFSET = timedelta(hours=6)
HOUR_WEIGHTS = [2, 1, 1, 0, 0, 1, 3, 6, 8, 7, 6, 6, 5, 5, 6, 6, 7, 9, 10, 9, 8, 7, 5, 3]


def fake_uuid(rng):
    return str(uuid.UUID(int=rng.getrandbits(128), version=4))


def make_recording(rng, year, number):
    # La mediana baja unos 3 s por año para que la muestra tenga una tendencia detectable.
    median_s = 225 - 3 * (year - 2015)
    length = int(median_s * 1000 * rng.lognormvariate(0, 0.28))
    dirt = rng.random()
    if dirt < 0.02:
        length = None
    elif dirt < 0.03:
        length = rng.choice([4_000, 3_600_000])

    artists = [f"Artista {rng.randint(1, 400):03d}"]
    if rng.random() < 0.15 + 0.01 * (year - 2015):
        artists.append(f"Artista {rng.randint(401, 600)}")

    return {
        "id": fake_uuid(rng),
        "title": f"Canción {year}-{number:04d}",
        "length": length,
        "video": True if rng.random() < 0.02 else None,
        "first-release-date": f"{year}-{rng.randint(1, 12):02d}-{rng.randint(1, 28):02d}",
        "artist-credit": [{"name": name, "artist": {"name": name}} for name in artists],
    }


def make_catalog(rng, first_year, last_year):
    out = SAMPLE / "catalog"
    out.mkdir(parents=True, exist_ok=True)
    for year in range(first_year, last_year + 1):
        recordings = [make_recording(rng, year, n) for n in range(PAGE_SIZE * PAGES_PER_YEAR)]
        for _ in range(5):
            source, target = rng.sample(range(len(recordings)), 2)
            recordings[target] = recordings[source]
        for page in range(PAGES_PER_YEAR):
            offset = page * PAGE_SIZE
            body = {
                "count": 100_000,
                "offset": offset,
                "recordings": recordings[offset : offset + PAGE_SIZE],
            }
            path = out / f"{year}_{offset:06d}.json"
            path.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8", newline="\n")


def make_tracks(rng):
    """120 artistas; cada uno aparece a partir de cierto año, para poder medir descubrimientos."""
    tracks = []
    for artist in range(1, 121):
        since = 2022 if artist <= 60 else rng.randint(2022, 2025)
        popularity = 1 / artist**0.7
        for song in range(1, rng.randint(4, 12)):
            tracks.append(
                {
                    "since": since,
                    "weight": popularity * rng.uniform(0.3, 1.5),
                    "artist": f"Artista {artist:03d}",
                    "album": f"Álbum {artist:03d}-{(song - 1) // 5 + 1}",
                    "track": f"Canción {artist:03d}-{song:02d}",
                    "uri": f"spotify:track:sample{artist:03d}{song:02d}",
                    "duration_ms": rng.randint(130_000, 290_000),
                }
            )
    return tracks


def make_play(rng, track, end, platform, shuffle):
    skipped = rng.random() < (0.30 if shuffle else 0.15)
    is_podcast = rng.random() < 0.01
    ms_played = rng.randint(1_000, 29_000) if skipped else track["duration_ms"]
    return ms_played, {
        "ts": end,
        "username": "usuario_de_muestra",
        "platform": platform,
        "ms_played": ms_played,
        "conn_country": "ZZ",
        "ip_addr_decrypted": "192.0.2.1",
        "user_agent_decrypted": "agente_de_muestra",
        "master_metadata_track_name": None if is_podcast else track["track"],
        "master_metadata_album_artist_name": None if is_podcast else track["artist"],
        "master_metadata_album_album_name": None if is_podcast else track["album"],
        "spotify_track_uri": None if is_podcast else track["uri"],
        "episode_name": "Episodio de muestra" if is_podcast else None,
        "episode_show_name": "Podcast de muestra" if is_podcast else None,
        "spotify_episode_uri": "spotify:episode:sample" if is_podcast else None,
        "reason_start": "clickrow" if rng.random() < 0.2 else "trackdone",
        "reason_end": "fwdbtn" if skipped else "trackdone",
        "shuffle": shuffle,
        "skipped": skipped,
        "offline": False,
        "offline_timestamp": None,
        "incognito_mode": False,
    }


def make_listening(rng):
    tracks = make_tracks(rng)
    plays_by_year = {}
    day = LISTENING_START
    while day <= LISTENING_END:
        available = [t for t in tracks if t["since"] <= day.year]
        weights = [t["weight"] for t in available]
        sessions = rng.choices([0, 1, 2], weights=[15, 60, 25])[0]
        hours = sorted(set(rng.choices(range(24), weights=HOUR_WEIGHTS, k=sessions)))
        clock = day
        for hour in hours:
            clock = max(clock, day + timedelta(hours=hour, minutes=rng.randint(0, 59)))
            platform = rng.choices(["android", "windows", "web_player"], weights=[65, 28, 7])[0]
            shuffle = rng.random() < 0.55
            for track in rng.choices(available, weights=weights, k=rng.randint(4, 22)):
                ms_played, play = make_play(rng, track, None, platform, shuffle)
                clock += timedelta(milliseconds=ms_played)
                # En el export real, ts es el momento en que terminó la reproducción, en UTC.
                utc = clock + UTC_OFFSET
                play["ts"] = utc.strftime("%Y-%m-%dT%H:%M:%SZ")
                plays_by_year.setdefault(utc.year, []).append(play)
        day += timedelta(days=1)

    out = SAMPLE / "listening"
    out.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out / "my_spotify_data.zip", "w") as archive:
        for index, (year, plays) in enumerate(sorted(plays_by_year.items())):
            # Fecha fija para que el zip sea idéntico en cada corrida.
            info = zipfile.ZipInfo(
                f"Spotify Extended Streaming History/Streaming_History_Audio_{year}_{index}.json",
                date_time=(2026, 1, 1, 0, 0, 0),
            )
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, json.dumps(plays, ensure_ascii=False))
    return sum(len(plays) for plays in plays_by_year.values())


def main():
    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    first_year, last_year = config["catalog"]["years"]
    make_catalog(random.Random(config["seed"]), first_year, last_year)
    plays = make_listening(random.Random(config["seed"]))
    recordings = (last_year - first_year + 1) * PAGES_PER_YEAR * PAGE_SIZE
    print(f"Catálogo: {recordings} grabaciones, {first_year}-{last_year}")
    print(f"Mi música: {plays} reproducciones, {LISTENING_START.year}-{LISTENING_END.year}")


if __name__ == "__main__":
    main()
