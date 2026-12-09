import argparse
from pathlib import Path

from weather_enrichment import meteo_enrichment


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Add D0 weather and FWI fields to a geocoded county CSV."
    )
    parser.add_argument("input", type=Path, help="Geocoded event CSV.")
    parser.add_argument("output", type=Path, help="Final weather-enriched CSV.")
    parser.add_argument(
        "--geojson",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "data" / "romania_judete.geojson",
        help="Romanian county boundaries used for county-centroid fallback.",
    )
    args = parser.parse_args()
    result = meteo_enrichment(args.input, args.output, args.geojson)
    print(f"Weather-enriched data saved to {result}")


if __name__ == "__main__":
    main()
