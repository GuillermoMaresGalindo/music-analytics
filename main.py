import argparse
from pathlib import Path

import yaml

from src import musicbrainz

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description="Análisis de música")
    parser.add_argument("module", choices=["catalog"])
    parser.parse_args()

    config = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    musicbrainz.collect(config, ROOT / "data" / "raw" / "catalog")


if __name__ == "__main__":
    main()
