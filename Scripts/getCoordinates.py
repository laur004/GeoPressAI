import argparse
import pandas as pd
from geopy.exc import GeocoderServiceError, GeocoderTimedOut
from geopy.geocoders import Nominatim
from geopy.location import Location
import time
from pathlib import Path
from typing import Optional, Tuple

geolocator = Nominatim(user_agent="GeoPressAI_Master")
geolocator.timeout = 5
_GEOCODE_CACHE: dict[str, Optional[Location]] = {}

def _clean_value(value: object) -> str:
    if value is None:
        return ""
    value_text = str(value).strip()
    if value_text.lower() in {"nan", "<na>", "nat"}:
        return ""
    return value_text

def _build_address(*parts: str) -> str:
    return ", ".join(part for part in parts if part)

def _geocode(address: str) -> Optional[Location]:
    if not address:
        return None
    if address in _GEOCODE_CACHE:
        return _GEOCODE_CACHE[address]

    time.sleep(1.1)
    location = geolocator.geocode(address)
    _GEOCODE_CACHE[address] = location
    return location

def geolocate(row: pd.Series) -> Tuple[Optional[float], Optional[float], str]:
    jud = _clean_value(row.get("judet"))
    loc = _clean_value(row.get("localitate"))
    comuna = _clean_value(row.get("comuna"))
    spec = _clean_value(row.get("locatie_specifica"))

    if not jud or not (loc or comuna):
        return None, None, "eroare"

    precise_address = _build_address(spec, loc, comuna, jud, "România")
    settlement_address = _build_address(loc, comuna, jud, "România")

    for attempt in range(1, 4):
        try:
            if spec:
                location = _geocode(precise_address)
                if location:
                    return location.latitude, location.longitude, "precis"

            location = _geocode(settlement_address)
            if location:
                return location.latitude, location.longitude, "sat"
            return None, None, "eroare"
        except (GeocoderTimedOut, GeocoderServiceError) as error:
            if attempt == 3:
                print(f"Eroare Nominatim pentru '{settlement_address}': {error}")
                return None, None, "eroare"
            time.sleep(2 * attempt)

    return None, None, "eroare"

def geo_enrichment(in_file_name, out_file_name):
    df = pd.read_csv(in_file_name, dtype=str, keep_default_na=False)
    if "judet" not in df.columns or not {"localitate", "comuna"}.intersection(
        df.columns
    ):
        raise ValueError("Fișierul nu conține coloane de localizare pentru geocodare.")

    lats = []
    longs = []
    precs = []

    total = len(df)
    for row_number, (_, row) in enumerate(df.iterrows(), start=1):
        lat, longitude, precision = geolocate(row)

        lats.append(lat)
        longs.append(longitude)
        precs.append(precision)

        print(f"Terminat de procesat rândul {row_number}/{total}: {precision}", flush=True)

    df['latitudine'] = lats
    df['longitudine'] = longs
    df['precizie_geocodare'] = precs

    df.to_csv(out_file_name, index=False, encoding="utf-8-sig")
    print(f"Datasetul cu coordonate a fost salvat în: {out_file_name}")

def concat(main_file_name, extra_file_name):
    df1 = pd.read_csv(main_file_name)
    df2 = pd.read_csv(extra_file_name)
    df_concat = pd.concat([df1, df2], ignore_index=True)
    df_concat.to_csv(main_file_name, index=False, encoding="utf-8") 


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Geocode extracted fire events.")
    parser.add_argument(
        "--input",
        type=Path,
        default=Path("RadioBucuresti_incendii_AI_enrichment.csv"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("RadioBucuresti_incendii_geolocalizat.csv"),
    )
    args = parser.parse_args()
    geo_enrichment(args.input, args.output)