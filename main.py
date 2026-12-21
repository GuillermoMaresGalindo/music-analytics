import argparse
from pathlib import Path

import yaml

from src import catalog, listening, musicbrainz

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
SAMPLE = ROOT / "data" / "sample"


def run_catalog(config, sample):
    if sample:
        raw_dir = SAMPLE / "catalog"
    else:
        raw_dir = RAW / "catalog"
        musicbrainz.collect(config, raw_dir)
    catalog.print_summary(catalog.analyze(config, raw_dir))


def run_listening(config, sample):
    zip_paths = [] if sample else sorted(RAW.glob("*.zip"))
    source = "personal" if zip_paths else "sample"
    if not zip_paths:
        zip_paths = [SAMPLE / "listening" / "my_spotify_data.zip"]
    listening.print_summary(listening.analyze(config, zip_paths), source)


def main():
    parser = argparse.ArgumentParser(description="Análisis de música")
    parser.add_argument("module", choices=["catalog", "listening", "all"])
    parser.add_argument("--sample", action="store_true", help="usa data/sample/, sin red")
    args = parser.parse_args()

    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    if args.module in ("catalog", "all"):
        run_catalog(config, args.sample)
    if args.module in ("listening", "all"):
        run_listening(config, args.sample)


if __name__ == "__main__":
    main()
