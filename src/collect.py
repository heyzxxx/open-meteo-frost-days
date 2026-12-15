# Код подготовлен с помощью Codex.
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import requests


URL = "https://archive-api.open-meteo.com/v1/archive"
RAW_DIR = Path(__file__).resolve().parents[1] / "data" / "raw"
PARAMS = {
    # Москва, Санкт-Петербург, Казань
    "latitude": "55.75,59.94,55.79",
    "longitude": "37.62,30.31,49.12",
    "start_date": "2025-01-01",
    "end_date": "2025-03-31",
    "daily": "temperature_2m_mean",
    "timezone": "Europe/Moscow",
    "models": "era5_land",
}


def collect():
    response = requests.get(URL, params=PARAMS, timeout=30)
    response.raise_for_status()
    cities = response.json()
    if len(cities) != 3:
        raise ValueError("Ожидались данные для трёх городов")
    for city in cities:
        daily = city["daily"]
        if len(daily["time"]) != 90 or len(daily["temperature_2m_mean"]) != 90:
            raise ValueError("Для каждого города нужно 90 дат и температур")
    return response.content


def save_raw(content):
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(ZoneInfo("Europe/Moscow"))
    path = RAW_DIR / f"open_meteo_{now:%Y%m%d_%H%M%S_%f}.json"
    with path.open("xb") as file:
        file.write(content)
    return path


if __name__ == "__main__":
    try:
        content = collect()
    except requests.RequestException as error:
        raise SystemExit(f"Ошибка запроса к Open-Meteo: {error}")
    print("Снимок сохранён:", save_raw(content))
