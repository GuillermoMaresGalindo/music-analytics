"""Recolecta una muestra aleatoria de grabaciones de MusicBrainz por año de lanzamiento.

La búsqueda solo entrega los primeros 500 resultados de cada consulta, y el orden de los
empates cambia entre peticiones, así que paginar sesga la muestra y repite grabaciones.
En su lugar se eligen prefijos aleatorios del ID (un UUID) y se agrupan de modo que cada
consulta quepa completa en una sola página: un prefijo de 4 dígitos hexadecimales equivale
a cerca de 1 de cada 65,536 grabaciones del año, unas 20.
"""

import json
import random
import time

import requests

URL = "https://musicbrainz.org/ws/2/recording"
USER_AGENT = "music-analytics/1.0 (https://github.com/GuillermoMaresGalindo)"
PAGE_SIZE = 100
PREFIXES_PER_QUERY = 3
SECONDS_BETWEEN_REQUESTS = 1.1
MAX_ATTEMPTS = 30


class Client:
    def __init__(self):
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT
        self.requests_made = 0

    def search(self, query):
        params = {"query": query, "fmt": "json", "limit": PAGE_SIZE}
        retry_after = 0
        for attempt in range(MAX_ATTEMPTS):
            # 503 es frecuente (servidor ocupado): se respeta Retry-After y se suma 1 s por intento (máx. 10).
            time.sleep(SECONDS_BETWEEN_REQUESTS + retry_after + min(attempt, 10))
            self.requests_made += 1
            try:
                response = self.session.get(URL, params=params, timeout=30)
            except (requests.ConnectionError, requests.Timeout):
                continue
            if response.status_code == 503:
                retry_after = int(response.headers.get("Retry-After", 1))
                continue
            response.raise_for_status()
            return response.json()
        raise RuntimeError(
            f"MusicBrainz no respondió tras {MAX_ATTEMPTS} intentos. "
            "Vuelve a correr el comando: continúa donde se quedó."
        )


def fetch(client, raw_dir, year, prefixes):
    """Devuelve la respuesta desde data/raw/ si ya existe; si no, la descarga y la guarda."""
    path = raw_dir / f"{year}_{'-'.join(prefixes)}.json"
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))

    ids = " OR ".join(f"{prefix}*" for prefix in prefixes)
    page = client.search(f"firstreleasedate:[{year}-01-01 TO {year}-12-31] AND rid:({ids})")
    if page["count"] > PAGE_SIZE:
        raise RuntimeError(f"{path.name}: {page['count']} resultados no caben en una página")

    # Escribir y renombrar evita dejar un JSON a medias si se interrumpe la corrida.
    partial = path.with_suffix(".part")
    partial.write_text(json.dumps(page, ensure_ascii=False), encoding="utf-8")
    partial.replace(path)
    return page


def collect(config, raw_dir):
    raw_dir.mkdir(parents=True, exist_ok=True)
    first_year, last_year = config["catalog"]["years"]
    queries = config["catalog"]["queries_per_year"]
    rng = random.Random(config["seed"])
    prefixes = [f"{n:04x}" for n in rng.sample(range(16**4), queries * PREFIXES_PER_QUERY)]
    groups = [
        prefixes[i : i + PREFIXES_PER_QUERY] for i in range(0, len(prefixes), PREFIXES_PER_QUERY)
    ]

    client = Client()
    for year in range(first_year, last_year + 1):
        total = sum(len(fetch(client, raw_dir, year, group)["recordings"]) for group in groups)
        print(f"{year}: {total} grabaciones", flush=True)
    print(f"Peticiones a MusicBrainz: {client.requests_made}")
