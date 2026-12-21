"""¿Las canciones son cada vez más cortas? Limpieza, resultados por año y tendencias."""

from pathlib import Path

import duckdb
import numpy as np

from src.stats import yearly_trend

SQL = Path(__file__).resolve().parents[1] / "sql" / "catalog.sql"

# nombre: (columna de songs, estadística, factor para mostrar en segundos o porcentaje)
METRICS = {
    "median_s": ("duration_s", np.median, 1),
    "mean_s": ("duration_s", np.mean, 1),
    "short_pct": ("is_short", np.mean, 100),
    "collab_pct": ("is_collab", np.mean, 100),
}


def analyze(config, raw_dir):
    settings = config["catalog"]
    con = duckdb.connect()
    con.execute("SET VARIABLE raw_glob = ?", [(raw_dir / "*.json").as_posix()])
    for name in ("min_duration_s", "max_duration_s", "short_song_s"):
        con.execute(f"SET VARIABLE {name} = {int(settings[name])}")
    con.execute(SQL.read_text(encoding="utf-8"))

    songs = con.table("songs").df()
    trends = {}
    for metric, (column, statistic, factor) in METRICS.items():
        values = {
            year: group[column].to_numpy(dtype=float) * factor
            for year, group in songs.groupby("year")
        }
        trends[metric] = yearly_trend(values, statistic, config["seed"])

    return {
        "by_year": con.table("catalog_by_year").df(),
        "quality": con.table("catalog_quality").df(),
        "trends": trends,
    }


def print_summary(result):
    print(result["by_year"].round(1).to_string(index=False))
    print()
    print(result["quality"].round(1).to_string(index=False))
    print()
    for metric, trend in result["trends"].items():
        low, high = trend["slope_ci"]
        print(
            f"{metric}: {trend['slope']:+.2f} por año (IC 95% {low:+.2f} a {high:+.2f}), "
            f"Mann-Kendall tau={trend['tau']:+.2f} p={trend['p_value']:.4f}"
        )
