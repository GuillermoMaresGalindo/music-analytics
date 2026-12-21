-- Parte de la tabla raw_plays que registra src/listening.py, sin campos privados.
-- Variables: skip_ms, session_gap_min.
-- started_at y ended_at están en UTC; local_start, en la zona horaria de config.yaml.

CREATE OR REPLACE TABLE listens AS
SELECT
    started_at,
    ended_at,
    local_start,
    year(local_start) AS year,
    ms_played,  -- entero: las sumas son exactas y no dependen del orden
    artist,
    track,
    -- El export trae modelo y versión del dispositivo; solo se conserva la familia.
    CASE
        WHEN platform ILIKE '%partner%' OR platform ILIKE '%cast%' OR platform ILIKE '%tv%' THEN 'Otros'
        WHEN platform ILIKE '%web%' THEN 'Web'
        WHEN platform ILIKE '%android%' THEN 'Android'
        WHEN platform ILIKE '%ios%' OR platform ILIKE '%iphone%' OR platform ILIKE '%ipad%' THEN 'iOS'
        WHEN platform ILIKE '%windows%' THEN 'Windows'
        WHEN platform ILIKE '%os x%' OR platform ILIKE '%osx%' OR platform ILIKE '%mac%' THEN 'macOS'
        ELSE 'Otros'
    END AS platform,
    shuffle,
    ms_played < getvariable('skip_ms') AS is_skip
FROM (SELECT DISTINCT * FROM raw_plays)
WHERE track IS NOT NULL AND artist IS NOT NULL;  -- sin esto son podcasts o audiolibros

CREATE OR REPLACE TABLE hours_by_month AS
SELECT year, month(local_start) AS month, sum(ms_played) / 3600000.0 AS hours
FROM listens
GROUP BY ALL
ORDER BY ALL;

CREATE OR REPLACE TABLE heatmap AS
SELECT year, isodow(local_start) AS weekday, hour(local_start) AS hour, sum(ms_played) / 3600000.0 AS hours
FROM listens
GROUP BY ALL
ORDER BY year, weekday, hour;

CREATE OR REPLACE TABLE top_artists AS
SELECT year, artist, sum(ms_played) / 3600000.0 AS hours, count(*) FILTER (NOT is_skip) AS plays
FROM listens
GROUP BY year, artist
QUALIFY row_number() OVER (PARTITION BY year ORDER BY sum(ms_played) / 3600000.0 DESC, artist) <= 10
ORDER BY year, hours DESC, artist;

CREATE OR REPLACE TABLE top_tracks AS
SELECT year, artist, track, count(*) FILTER (NOT is_skip) AS plays, sum(ms_played) / 3600000.0 AS hours
FROM listens
GROUP BY year, artist, track
QUALIFY row_number() OVER (PARTITION BY year ORDER BY count(*) FILTER (NOT is_skip) DESC, sum(ms_played) / 3600000.0 DESC, artist, track) <= 10
ORDER BY year, plays DESC, hours DESC, artist, track;

-- Una sesión termina cuando pasan más de session_gap_min minutos sin música.
CREATE OR REPLACE TABLE sessions AS
WITH marked AS (
    SELECT
        *,
        coalesce(
            started_at - lag(ended_at) OVER (ORDER BY ended_at, started_at)
                > to_minutes(getvariable('session_gap_min')),
            true
        ) AS is_new
    FROM listens
),
numbered AS (
    SELECT *, sum(is_new::INTEGER) OVER (ORDER BY ended_at, started_at ROWS UNBOUNDED PRECEDING) AS session_id
    FROM marked
)
SELECT
    session_id,
    year(min(local_start)) AS year,
    date_diff('second', min(started_at), max(ended_at)) / 60.0 AS minutes,
    count(*) AS plays
FROM numbered
GROUP BY session_id
ORDER BY session_id;

-- Días seguidos con música: al restar el número de fila, los días consecutivos dan la misma fecha.
CREATE OR REPLACE TABLE streaks AS
WITH days AS (
    SELECT DISTINCT CAST(local_start AS DATE) AS day FROM listens
),
islands AS (
    SELECT day, day - CAST(row_number() OVER (ORDER BY day) AS INTEGER) AS island FROM days
)
SELECT min(day) AS start_day, year(start_day) AS start_year, count(*) AS days
FROM islands
GROUP BY island
ORDER BY start_day;

CREATE OR REPLACE TABLE discoveries AS
SELECT year, count(*) AS new_artists
FROM (SELECT artist, min(year) AS year FROM listens WHERE NOT is_skip GROUP BY artist)
GROUP BY year;

CREATE OR REPLACE TABLE skips AS
SELECT 'hour' AS dimension, hour(local_start)::VARCHAR AS value,
       count(*) AS plays, 100 * avg(is_skip::INTEGER) AS skip_pct
FROM listens GROUP BY ALL
UNION ALL
SELECT 'platform', platform, count(*), 100 * avg(is_skip::INTEGER)
FROM listens GROUP BY ALL
UNION ALL
SELECT 'shuffle', CASE WHEN shuffle THEN 'Aleatorio' ELSE 'En orden' END,
       count(*), 100 * avg(is_skip::INTEGER)
FROM listens GROUP BY ALL
ORDER BY dimension, try_cast(value AS INTEGER), value;

CREATE OR REPLACE TABLE listening_by_year AS
WITH totals AS (
    SELECT
        year,
        sum(ms_played) / 3600000.0 AS hours,
        count(*) AS plays,
        count(DISTINCT CAST(local_start AS DATE)) AS active_days,
        count(DISTINCT artist) AS artists,
        100 * avg(is_skip::INTEGER) AS skip_pct
    FROM listens
    GROUP BY year
),
session_stats AS (
    SELECT year, count(*) AS sessions, median(minutes) AS median_session_min
    FROM sessions
    GROUP BY year
)
SELECT totals.*, sessions, median_session_min, coalesce(new_artists, 0) AS new_artists
FROM totals
LEFT JOIN session_stats USING (year)
LEFT JOIN discoveries USING (year)
ORDER BY year;
