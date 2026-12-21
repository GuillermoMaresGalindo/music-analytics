-- Variables que define src/catalog.py: raw_glob, min_duration_s, max_duration_s, short_song_s.

-- Una fila por grabación, sin duplicados. El esquema explícito evita que DuckDB adivine
-- tipos: algunas fechas traen solo el año.
CREATE OR REPLACE TABLE recordings AS
WITH pages AS (
    SELECT unnest(recordings) AS r
    FROM read_json(
        getvariable('raw_glob'),
        columns = {
            recordings: 'STRUCT(
                id VARCHAR,
                length BIGINT,
                video BOOLEAN,
                "first-release-date" VARCHAR,
                "artist-credit" STRUCT(name VARCHAR)[]
            )[]'
        }
    )
)
SELECT DISTINCT ON (r.id)
    r.id AS id,
    CAST(left(r."first-release-date", 4) AS INTEGER) AS year,
    r.length / 1000.0 AS duration_s,
    coalesce(r.video, false) AS is_video,
    len(r."artist-credit") > 1 AS is_collab
FROM pages
ORDER BY r.id;

CREATE OR REPLACE TABLE songs AS
SELECT
    id,
    year,
    duration_s,
    duration_s < getvariable('short_song_s') AS is_short,
    is_collab
FROM recordings
WHERE NOT is_video
  AND duration_s BETWEEN getvariable('min_duration_s') AND getvariable('max_duration_s')
ORDER BY id;

CREATE OR REPLACE TABLE catalog_by_year AS
SELECT
    year,
    count(*) AS songs,
    median(duration_s) AS median_s,
    avg(duration_s) AS mean_s,
    quantile_cont(duration_s, 0.25) AS q1_s,
    quantile_cont(duration_s, 0.75) AS q3_s,
    100 * avg(is_short::INTEGER) AS short_pct,
    100 * avg(is_collab::INTEGER) AS collab_pct
FROM songs
GROUP BY year
ORDER BY year;

-- Cuánto se descarta por año: si cambia con el tiempo, puede sesgar la tendencia.
CREATE OR REPLACE TABLE catalog_quality AS
SELECT
    year,
    count(*) AS recordings,
    100 * avg((duration_s IS NULL)::INTEGER) AS missing_duration_pct,
    100 * avg(is_video::INTEGER) AS video_pct,
    100 * avg(coalesce(
        duration_s NOT BETWEEN getvariable('min_duration_s') AND getvariable('max_duration_s'),
        false
    )::INTEGER) AS extreme_pct
FROM recordings
GROUP BY year
ORDER BY year;
