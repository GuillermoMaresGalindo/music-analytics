import json
import re
import zipfile

import pytest
import requests

import main
from src import listening, musicbrainz

CONFIG = main.yaml.safe_load((main.ROOT / "config.yaml").read_text(encoding="utf-8"))
SAMPLE_ZIP = main.SAMPLE / "listening" / "my_spotify_data.zip"
PRIVATE_VALUES = ["usuario_de_muestra", "192.0.2.1", "agente_de_muestra", '"ZZ"']


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def blocked(*args, **kwargs):
        raise AssertionError("La prueba intentó usar la red")

    monkeypatch.setattr(requests.Session, "get", blocked)
    monkeypatch.setattr(musicbrainz.time, "sleep", lambda seconds: None)


@pytest.fixture(scope="module")
def sample_output(tmp_path_factory):
    output = tmp_path_factory.mktemp("output")
    main.run_catalog(CONFIG, True, output)
    main.run_listening(CONFIG, True, output)
    return output


@pytest.fixture(params=["sample/catalog", "sample/listening", "published/catalog"])
def insights_text(request, sample_output):
    """Los JSON recién generados con la muestra y los que están versionados en output/."""
    kind, name = request.param.split("/")
    folder = sample_output if kind == "sample" else main.OUTPUT
    return (folder / f"{name}.json").read_text(encoding="utf-8")


# --- Origen de los datos ---


def test_published_json_uses_real_data():
    for path in main.OUTPUT.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["source"] in {"musicbrainz", "personal"}, path.name


def test_listening_without_export_writes_nothing(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "RAW", tmp_path / "raw")
    main.run_listening(CONFIG, False, tmp_path)
    assert not (tmp_path / "listening.json").exists()


# --- Contrato y privacidad ---


def test_contract(insights_text):
    data = json.loads(insights_text)
    assert set(data) == {
        "project", "generated_at", "source", "kpis", "charts", "highlights", "limitations",
    }
    assert data["source"] in {"sample", "musicbrainz", "personal"}
    assert data["kpis"] and data["charts"] and data["highlights"] and data["limitations"]
    for kpi in data["kpis"]:
        assert set(kpi) == {"label", "value", "unit", "delta"}
    for chart in data["charts"]:
        assert set(chart) == {"id", "type", "title", "x", "series", "filter_key", "data"}
        assert chart["type"] in {"line", "bar", "area", "heatmap"}
        assert chart["data"], chart["id"]
        needed = {chart["x"], *(series["key"] for series in chart["series"])}
        if chart["filter_key"]:
            needed.add(chart["filter_key"])
        for row in chart["data"]:
            assert needed <= set(row), chart["id"]
            assert None not in row.values(), chart["id"]


def test_no_private_data(insights_text):
    data = json.loads(insights_text)
    del data["generated_at"]
    text = json.dumps(data, ensure_ascii=False)
    for value in PRIVATE_VALUES:
        assert value not in text
    assert not re.search(r"\b\d{1,3}(\.\d{1,3}){3}\b", text), "parece una IP"
    assert not re.search(r"\d{4}-\d{2}-\d{2}", text), "fecha exacta"
    assert not re.search(r"\d{2}:\d{2}:\d{2}", text), "hora exacta"

    allowed = {"year", "month", "weekday", "hour", "hours", "artist", "track", "plays", "platform",
               "shuffle", "skip_pct", "new_artists", "sessions", "median_session_min"}
    if data["project"] == "music-listening":
        for chart in data["charts"]:
            for row in chart["data"]:
                assert set(row) <= allowed, chart["id"]


def test_private_fields_are_dropped_on_read():
    with zipfile.ZipFile(SAMPLE_ZIP) as archive:
        raw = archive.read(archive.namelist()[0]).decode("utf-8")
    assert all(value in raw for value in PRIVATE_VALUES), "la muestra ya no prueba nada"

    plays = listening.read_exports([SAMPLE_ZIP], "America/Monterrey")
    assert set(plays.columns) == {
        "ms_played", "track", "artist", "platform", "shuffle", "started_at", "ended_at", "local_start",
    }


# --- Catálogo ---


def test_catalog_recovers_known_trend():
    # El generador baja la mediana 3 s por año.
    result = main.catalog.analyze(CONFIG, main.SAMPLE / "catalog")
    low, high = result["trends"]["median_s"]["slope_ci"]
    assert low < -3 < high
    assert result["trends"]["median_s"]["p_value"] < 0.05


def test_catalog_cleaning(tmp_path):
    def recording(id, length=200_000, video=None, date="2020", artists=1):
        return {
            "id": id, "length": length, "video": video, "first-release-date": date,
            "artist-credit": [{"name": f"A{n}"} for n in range(artists)],
        }

    for year in (2020, 2021):
        page = {"recordings": [
            recording(f"{year}-ok", date=str(year)),
            recording(f"{year}-ok", date=str(year)),
            recording(f"{year}-short", length=149_999, date=f"{year}-05-01", artists=2),
            recording(f"{year}-video", video=True, date=str(year)),
            recording(f"{year}-null", length=None, date=str(year)),
            recording(f"{year}-long", length=3_600_000, date=str(year)),
        ]}
        (tmp_path / f"{year}.json").write_text(json.dumps(page), encoding="utf-8")

    by_year = main.catalog.analyze(CONFIG, tmp_path)["by_year"]
    assert by_year["songs"].tolist() == [2, 2]
    assert by_year["short_pct"].tolist() == [50, 50]
    assert by_year["collab_pct"].tolist() == [50, 50]


# --- Recolector ---


class FakeResponse:
    def __init__(self, status, body=None):
        self.status_code, self.body, self.headers = status, body, {"Retry-After": "1"}

    def json(self):
        return self.body

    def raise_for_status(self):
        assert self.status_code == 200


def test_collector_retries_and_resumes(tmp_path, monkeypatch, capsys):
    calls = []

    def busy_then_ok(self, url, **kwargs):
        calls.append(url)
        if len(calls) % 2:
            return FakeResponse(503)
        return FakeResponse(200, {"count": 1, "recordings": [{"id": "x"}]})

    monkeypatch.setattr(requests.Session, "get", busy_then_ok)
    config = {"seed": 1, "catalog": {"years": [2020, 2021], "queries_per_year": 3}}
    musicbrainz.collect(config, tmp_path)
    assert len(list(tmp_path.glob("*.json"))) == 6
    assert len(calls) == 12

    musicbrainz.collect(config, tmp_path)
    assert len(calls) == 12
    assert capsys.readouterr().out.endswith("Peticiones a MusicBrainz: 0\n")


def test_collector_rejects_incomplete_page(tmp_path, monkeypatch):
    monkeypatch.setattr(
        requests.Session, "get", lambda *a, **k: FakeResponse(200, {"count": 101, "recordings": []})
    )
    with pytest.raises(RuntimeError, match="no caben"):
        musicbrainz.fetch(musicbrainz.Client(), tmp_path, 2020, ["0000"])
    assert not list(tmp_path.iterdir())


# --- Mi música ---


def make_zip(path, plays, name="Streaming_History_Audio_2024_0.json"):
    rows = [
        {
            "ts": ts, "ms_played": ms, "master_metadata_track_name": track,
            "master_metadata_album_artist_name": track and "Artist", "platform": platform,
            "shuffle": False,
        }
        for ts, ms, track, platform in plays
    ]
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr(f"Spotify Extended Streaming History/{name}", json.dumps(rows))
    return path


def test_listening_rules(tmp_path):
    path = make_zip(tmp_path / "export.zip", [
        # 05:30 UTC del 1 de enero es 23:30 del 31 de diciembre en Monterrey.
        ("2024-01-01T05:33:00Z", 180_000, "A", "Android OS 14 API 34 (marca, modelo)"),
        ("2024-01-01T05:33:00Z", 180_000, "A", "Android OS 14 API 34 (marca, modelo)"),  # duplicado
        ("2024-01-02T18:00:00Z", 180_000, "A", "iOS 17.2 (iPhone15,2)"),
        ("2024-01-02T18:33:00Z", 180_000, "B", "web_player windows 10;chrome"),  # pausa de 30 min: misma sesión
        ("2024-01-02T19:06:01Z", 180_000, "C", "Windows 10 (10.0.19045; x64)"),  # 30 min y 1 s: sesión nueva
        ("2024-01-02T19:06:30Z", 29_000, "D", "windows"),  # skip
        ("2024-01-02T20:00:00Z", 900_000, None, "windows"),  # podcast
    ])
    result = listening.analyze(CONFIG, [path])
    by_year = result["listening_by_year"].set_index("year")
    assert by_year["plays"].to_dict() == {2023: 1, 2024: 4}
    assert by_year["sessions"].to_dict() == {2023: 1, 2024: 2}
    assert by_year.loc[2024, "skip_pct"] == 25
    assert by_year.loc[2023, "hours"] == pytest.approx(0.05)
    assert result["streaks"]["days"].tolist() == [1, 1]

    skips = result["skips"]
    platforms = set(skips.loc[skips["dimension"] == "platform", "value"])
    assert platforms == {"Android", "iOS", "Web", "Windows"}


def test_wrong_export_is_explained(tmp_path):
    path = make_zip(tmp_path / "export.zip", [], name="StreamingHistory_music_0.json")
    with pytest.raises(SystemExit, match="Extended streaming history"):
        listening.analyze(CONFIG, [path])
