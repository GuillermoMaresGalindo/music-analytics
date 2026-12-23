import argparse
from pathlib import Path

import yaml

from src import catalog, insights, listening, musicbrainz

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
SAMPLE = ROOT / "data" / "sample"
OUTPUT = ROOT / "output"


def run_catalog(config, sample, output):
    if sample:
        raw_dir, source = SAMPLE / "catalog", "sample"
    else:
        raw_dir, source = RAW / "catalog", "musicbrainz"
        musicbrainz.collect(config, raw_dir)
    result = catalog.analyze(config, raw_dir)
    catalog.print_summary(result)
    insights.write(insights.build_catalog(result, source), output / "catalog.json")


def run_listening(config, sample, output):
    if sample:
        zip_paths, source = [SAMPLE / "listening" / "my_spotify_data.zip"], "sample"
    else:
        zip_paths, source = sorted(RAW.glob("*.zip")), "personal"
        if not zip_paths:
            print("Mi música: falta el export de Spotify en data/raw/. No se generó nada.")
            return
    result = listening.analyze(config, zip_paths)
    listening.print_summary(result, source)
    insights.write(insights.build_listening(result, source), output / "listening.json")


def main():
    parser = argparse.ArgumentParser(description="Análisis de música")
    parser.add_argument("module", choices=["catalog", "listening", "all"])
    parser.add_argument("--sample", action="store_true", help="usa data/sample/, sin red")
    args = parser.parse_args()

    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    # La muestra va a una carpeta aparte para no pisar los resultados reales.
    output = OUTPUT / "sample" if args.sample else OUTPUT
    if args.module in ("catalog", "all"):
        run_catalog(config, args.sample, output)
    if args.module in ("listening", "all"):
        run_listening(config, args.sample, output)


if __name__ == "__main__":
    main()
