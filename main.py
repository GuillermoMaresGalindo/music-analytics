import argparse
from pathlib import Path

import yaml

from src import catalog, musicbrainz

ROOT = Path(__file__).resolve().parent


def run_catalog(config, sample):
    if sample:
        raw_dir = ROOT / "data" / "sample" / "catalog"
    else:
        raw_dir = ROOT / "data" / "raw" / "catalog"
        musicbrainz.collect(config, raw_dir)
    catalog.print_summary(catalog.analyze(config, raw_dir))


def main():
    parser = argparse.ArgumentParser(description="Análisis de música")
    parser.add_argument("module", choices=["catalog"])
    parser.add_argument("--sample", action="store_true", help="usa data/sample/, sin red")
    args = parser.parse_args()

    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    run_catalog(config, args.sample)


if __name__ == "__main__":
    main()
