"""Convierte los análisis en los JSON que lee el sitio. Los textos van en inglés, como el sitio.

Todo lo que se publica es agregado: no salen reproducciones individuales, días ni horas exactas.
"""

import json
from datetime import date

WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def kpi(label, value, unit="", delta=None):
    return {"label": label, "value": value, "unit": unit, "delta": delta}


def chart(id, type, title, x, series, data, filter_key=None):
    return {
        "id": id,
        "type": type,
        "title": title,
        "x": x,
        "series": [{"key": key, "label": label} for key, label in series.items()],
        "filter_key": filter_key,
        "data": data,
    }


def records(frame, columns, decimals=1):
    """Filas como dicts con tipos nativos de Python, redondeadas."""
    return json.loads(frame[columns].round(decimals).to_json(orient="records"))


def minutes(seconds):
    whole = round(seconds)
    return f"{whole // 60}:{whole % 60:02d}"


def is_clear(trend):
    """Tendencia clara: el IC de la pendiente no incluye 0 y Mann-Kendall da p < 0.05."""
    low, high = trend["slope_ci"]
    return low * high > 0 and trend["p_value"] < 0.05


def trend_text(subject, trend, unit):
    low, high = trend["slope_ci"]
    interval = f"95% CI {low:+.1f} to {high:+.1f}"
    if not is_clear(trend):
        return f"{subject} shows no clear trend ({interval} {unit} per year)."
    direction = "fell" if trend["slope"] < 0 else "rose"
    return f"{subject} {direction} by about {abs(trend['slope']):.1f} {unit} per year ({interval})."


def build_catalog(result, source):
    by_year, trends, quality = result["by_year"].copy(), result["trends"], result["quality"]
    for metric in ("median_s", "short_pct", "collab_pct"):
        intervals = by_year["year"].map(trends[metric]["yearly_ci"])
        by_year[f"{metric}_low"] = intervals.str[0]
        by_year[f"{metric}_high"] = intervals.str[1]
    first, last = by_year.iloc[0], by_year.iloc[-1]
    first_year, last_year = int(first["year"]), int(last["year"])

    def change(metric):
        return round(float(last[metric] - first[metric]), 1)

    limitations = [
        "MusicBrainz is edited by a community. This describes what gets catalogued, "
        "not what people listen to most.",
        "Each year is a random sample, so yearly values carry sampling error. "
        "Confidence intervals cover that error only.",
        f"Recordings with no duration are dropped: {quality.iloc[0]['missing_duration_pct']:.1f}% "
        f"in {first_year} and {quality.iloc[-1]['missing_duration_pct']:.1f}% in {last_year}.",
        "Release year is the earliest date known to MusicBrainz and may change as it is edited.",
    ]
    if source == "sample":
        limitations.insert(0, "Synthetic sample data. The numbers do not describe real music.")

    return {
        "project": "music-catalog",
        "generated_at": date.today().isoformat(),
        "source": source,
        "kpis": [
            kpi(f"Median song length in {last_year}", round(float(last["median_s"]), 1), "s", change("median_s")),
            kpi(f"Songs under 2:30 in {last_year}", round(float(last["short_pct"]), 1), "%", change("short_pct")),
            kpi("Median length change per year", round(trends["median_s"]["slope"], 1), "s"),
            kpi("Songs analyzed", int(by_year["songs"].sum())),
        ],
        "charts": [
            chart(
                "duration", "line", "Song length by release year (seconds)", "year",
                {"median_s": "Median", "mean_s": "Mean"},
                records(by_year, ["year", "median_s", "median_s_low", "median_s_high", "mean_s", "q1_s", "q3_s"]),
            ),
            chart(
                "short_songs", "line", "Songs under 2:30 (%)", "year",
                {"short_pct": "Under 2:30"},
                records(by_year, ["year", "short_pct", "short_pct_low", "short_pct_high"]),
            ),
            chart(
                "collaborations", "line", "Songs with two or more credited artists (%)", "year",
                {"collab_pct": "Collaborations"},
                records(by_year, ["year", "collab_pct", "collab_pct_low", "collab_pct_high"]),
            ),
        ],
        "highlights": [
            f"The median song went from {minutes(first['median_s'])} in {first_year} "
            f"to {minutes(last['median_s'])} in {last_year}.",
            trend_text("Median length", trends["median_s"], "seconds"),
            trend_text("The share of songs under 2:30", trends["short_pct"], "points"),
            trend_text("The share of collaborations", trends["collab_pct"], "points"),
        ],
        "limitations": limitations,
    }


def build_listening(result, source):
    by_year, skips = result["listening_by_year"], result["skips"]
    heatmap = result["heatmap"].copy()
    heatmap["weekday"] = heatmap["weekday"].map(lambda day: WEEKDAYS[day - 1])
    total_hours = by_year["hours"].sum()
    skip_pct = (by_year["skip_pct"] * by_year["plays"]).sum() / by_year["plays"].sum()
    streak = int(result["streaks"]["days"].max())
    peak_hour = int(heatmap.groupby("hour")["hours"].sum().idxmax())
    top_year = by_year.loc[by_year["hours"].idxmax()]

    highlights = [
        f"{int(top_year['year'])} was the year with the most listening: {top_year['hours']:.0f} hours.",
        f"The busiest hour of the day is {peak_hour}:00.",
        f"The longest streak is {streak} days in a row with music.",
    ]
    shuffle = skips[skips["dimension"] == "shuffle"].set_index("value")["skip_pct"]
    if {"Shuffle", "In order"} <= set(shuffle.index):
        highlights.append(
            f"{shuffle['Shuffle']:.0f}% of plays are skipped on shuffle, "
            f"against {shuffle['In order']:.0f}% in order."
        )

    limitations = [
        "Descriptive only: it shows habits, not their causes.",
        "A skip is any play under 30 seconds.",
        f"Every artist counts as new in {int(by_year.iloc[0]['year'])}, the first year of the history.",
        "The first and last years may be incomplete. Podcasts are excluded.",
    ]
    if source == "sample":
        limitations.insert(0, "Synthetic sample data. The numbers do not describe a real person.")

    def skip_chart(dimension, type, title):
        rows = skips[skips["dimension"] == dimension].rename(columns={"value": dimension})
        return chart(
            f"skips_by_{dimension}", type, title, dimension, {"skip_pct": "Skipped"},
            records(rows, [dimension, "skip_pct", "plays"]),
        )

    return {
        "project": "music-listening",
        "generated_at": date.today().isoformat(),
        "source": source,
        "kpis": [
            kpi("Hours listened", round(float(total_hours)), "h"),
            kpi("Artists", int(by_year["new_artists"].sum())),
            kpi("Longest streak", streak, "days"),
            kpi("Skipped plays", round(float(skip_pct), 1), "%"),
        ],
        "charts": [
            chart(
                "hours_by_year", "bar", "Hours by year", "year", {"hours": "Hours"},
                records(by_year, ["year", "hours"]),
            ),
            chart(
                "hours_by_month", "bar", "Hours by month", "month", {"hours": "Hours"},
                records(result["hours_by_month"], ["year", "month", "hours"]), "year",
            ),
            chart(
                "heatmap", "heatmap", "When I listen (hours by weekday and hour)", "hour",
                {"hours": "Hours"},
                records(heatmap, ["year", "weekday", "hour", "hours"]), "year",
            ),
            chart(
                "top_artists", "bar", "Top artists", "artist", {"hours": "Hours"},
                records(result["top_artists"], ["year", "artist", "hours", "plays"]), "year",
            ),
            chart(
                "top_tracks", "bar", "Top tracks", "track", {"plays": "Plays"},
                records(result["top_tracks"], ["year", "track", "artist", "plays"]), "year",
            ),
            chart(
                "new_artists", "bar", "Artists heard for the first time", "year",
                {"new_artists": "New artists"},
                records(by_year, ["year", "new_artists"]),
            ),
            chart(
                "sessions", "line", "Median session length (minutes)", "year",
                {"median_session_min": "Minutes"},
                records(by_year, ["year", "median_session_min", "sessions"]),
            ),
            skip_chart("hour", "line", "Skipped plays by hour (%)"),
            skip_chart("platform", "bar", "Skipped plays by platform (%)"),
            skip_chart("shuffle", "bar", "Skipped plays: shuffle vs. in order (%)"),
        ],
        "highlights": highlights,
        "limitations": limitations,
    }


def write(insights, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(insights, ensure_ascii=False, indent=1, allow_nan=False)
    path.write_text(text + "\n", encoding="utf-8", newline="\n")
