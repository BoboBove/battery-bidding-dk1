"""
Henter spotpriser og produktions/forbrugsdata fra Energi Data Service.

Vi bruger:
    spotpriser         som target-variabel (dem vi vil forudsige) og som
                       den pris batteriet handler til
    produktion/forbrug som features til ML-modellen, siden priserne drives
                       af udbud og efterspørgsel

Vi stopper 30. sep 2025, hvor day-ahead gik fra time- til 15-min opløsning.
Så holder vi os til én konsistent tidsopløsning.

Krav: pip install pandas requests pyarrow
Output: ./data/spotprices.parquet og ./data/production_consumption.parquet
"""

import json
import requests
import pandas as pd
from pathlib import Path
from time import sleep


OUT_DIR = Path(__file__).resolve().parent
OUT_DIR.mkdir(exist_ok=True)

START = "2020-01-01"
END   = "2025-10-01"   # eksklusiv

# DK1 er Jylland/Fyn, DK2 er Sjælland. Vi tager begge så vi kan sammenligne.
PRICE_AREAS = ["DK1", "DK2"]

API_BASE = "https://api.energidataservice.dk/dataset"

# Vi henter i sider frem for én stor request, både for at være venlige ved
# API'et og for at kunne fejlsøge hvis noget går galt undervejs.
PAGE_SIZE = 100_000


def fetch_page(url: str, params: dict, max_retries: int = 6) -> dict:
    """Én GET med retry og backoff på 429 og forbigående 5xx-fejl."""
    delay = 5
    for attempt in range(max_retries):
        r = requests.get(url, params=params, timeout=120)
        if r.status_code == 429 or 500 <= r.status_code < 600:
            # Brug Retry-After hvis serveren giver den, ellers eksponentiel backoff.
            wait = int(r.headers.get("Retry-After", delay))
            print(f"    {r.status_code} - venter {wait}s og prøver igen ({attempt+1}/{max_retries})")
            sleep(wait)
            delay = min(delay * 2, 120)
            continue
        r.raise_for_status()
        return r.json()
    r.raise_for_status()   # sidste chance - lad fejlen boble op
    return {}


def fetch_dataset(dataset_name: str, price_areas: list[str]) -> pd.DataFrame:
    """Henter hele et datasæt filtreret på prisområder og tidsvindue."""
    url = f"{API_BASE}/{dataset_name}"
    frames = []
    offset = 0

    filter_json = json.dumps({"PriceArea": price_areas})

    while True:
        params = {
            "start":  START,
            "end":    END,
            "limit":  PAGE_SIZE,
            "offset": offset,
            "filter": filter_json,
        }
        data = fetch_page(url, params)
        records = data.get("records", [])
        if not records:
            break

        frames.append(pd.DataFrame(records))
        print(f"  {dataset_name}: {offset + len(records):,} rækker hentet")

        # Fik vi mindre end en fuld side er vi ved enden.
        if len(records) < PAGE_SIZE:
            break

        offset += PAGE_SIZE
        sleep(2)   # langsommere pace mellem sider for at undgå rate limit

    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()


def clean_and_save(df: pd.DataFrame, name: str, out_path: Path) -> None:
    """Konverterer timestamps, sorterer, gemmer og printer et resumé."""
    # HourDK bruger vi til at forstå ugedage og døgnrytme (dansk tid).
    # HourUTC er nyttig til modellering hvor sommertidsskift ellers roder.
    df["HourDK"]  = pd.to_datetime(df["HourDK"])
    df["HourUTC"] = pd.to_datetime(df["HourUTC"])

    df = df.sort_values(["PriceArea", "HourDK"]).reset_index(drop=True)
    df.to_parquet(out_path)

    print(f"  {name}: {len(df):,} rækker, {len(df.columns)} kolonner")
    print(f"    tidsrum:  {df['HourDK'].min()} → {df['HourDK'].max()}")
    print(f"    områder:  {sorted(df['PriceArea'].unique())}")
    print(f"    fil:      {out_path}")


def main() -> None:
    print(f"Henter data {START} → {END} for {PRICE_AREAS}\n")

    # Spotpriser er selve target-variablen og den pris batteriet handler til.
    print("[1/2] Elspotprices")
    prices = fetch_dataset("Elspotprices", PRICE_AREAS)
    clean_and_save(prices, "Spotpriser", OUT_DIR / "spotprices.parquet")

    # Produktion og forbrug driver prisen. Vind + sol + forbrug er de
    # vigtigste features, men vi tager hele datasættet og udvælger senere.
    # Vi kan kun bruge lag-features (i går, i forgårs, sidste uge) siden vi
    # ikke kender morgendagens realiserede produktion når vi byder.
    print("\n[2/2] ProductionConsumptionSettlement")
    prod = fetch_dataset("ProductionConsumptionSettlement", PRICE_AREAS)
    clean_and_save(prod, "Produktion/forbrug", OUT_DIR / "production_consumption.parquet")

    print(f"\nKolonner i produktions-datasæt:")
    for col in prod.columns:
        print(f"  - {col}")

    print(f"\nFærdig. Filer i: {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()