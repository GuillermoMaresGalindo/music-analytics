"""¿Cómo escucho música y cómo ha cambiado? Análisis descriptivo del export de Spotify."""

import json
import zipfile
from pathlib import Path, PurePosixPath

import duckdb
import pandas as pd

SQL = Path(__file__).resolve().parents[1] / "sql" / "listening.sql"

# Lista blanca: IP, país, usuario, user agent y todo lo demás se descarta al leer.
FIELDS = {
    "ts": "ts",
    "ms_played": "ms_played",
    "master_metadata_track_name": "track",
    "master_metadata_album_artist_name": "artist",
    "platform": "platform",
    "shuffle": "shuffle",
}

TABLES = [
    "listening_by_year",
    "hours_by_month",
    "heatmap",
    "top_artists",
    "top_tracks",
    "sessions",
    "streaks",
    "skips",
]


def read_exports(zip_paths, timezone):
    rows = []
    for zip_path in zip_paths:
        with zipfile.ZipFile(zip_path) as archive:
            for name in archive.namelist():
                if PurePosixPath(name).match("Streaming_History_Audio_*.json"):
                    plays = json.loads(archive.read(name))
                    rows += [{new: play.get(old) for old, new in FIELDS.items()} for play in plays]
    if not rows:
        raise SystemExit(
            "No hay archivos Streaming_History_Audio_*.json en el zip. "
            "Revisa que el export sea 'Extended streaming history'."
        )

    plays = pd.DataFrame(rows)
    # ts es el momento en que terminó la reproducción, en UTC.
    ended = pd.to_datetime(plays.pop("ts"), utc=True)
    started = ended - pd.to_timedelta(plays["ms_played"], unit="ms")
    plays["ended_at"] = ended.dt.tz_localize(None)
    plays["started_at"] = started.dt.tz_localize(None)
    plays["local_start"] = started.dt.tz_convert(timezone).dt.tz_localize(None)
    return plays


def analyze(config, zip_paths):
    settings = config["listening"]
    con = duckdb.connect()
    con.register("raw_plays", read_exports(zip_paths, settings["timezone"]))
    for name in ("skip_ms", "session_gap_min"):
        con.execute(f"SET VARIABLE {name} = {int(settings[name])}")
    con.execute(SQL.read_text(encoding="utf-8"))
    return {name: con.table(name).df() for name in TABLES}


def print_summary(result, source):
    print(f"Mi música (fuente: {source})")
    print(result["listening_by_year"].round(1).to_string(index=False))
    print()
    print(result["top_artists"].groupby("year").head(3).round(1).to_string(index=False))
    print()
    skips = result["skips"]
    print(skips[skips["dimension"] != "hour"].round(1).to_string(index=False))
    print()
    print(f"Racha más larga: {result['streaks']['days'].max()} días seguidos")
