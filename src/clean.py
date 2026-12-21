# Код подготовлен с помощью Codex.
import csv
import json
from datetime import date, timedelta
from math import isfinite
from pathlib import Path
from statistics import quantiles
from tempfile import TemporaryDirectory
from typing import NamedTuple


DATA_DIR = Path(__file__).resolve().parents[1] / "data"
RAW_PATH = DATA_DIR / "raw" / "open_meteo_20261215_200648_406301.json"
PROCESSED_DIR = DATA_DIR / "processed"
CITY_COORDINATES = {
    "Москва": (55.75, 37.62),
    "Санкт-Петербург": (59.94, 30.31),
    "Казань": (55.79, 49.12),
}
COORDINATE_TOLERANCE = 0.1
START_DATE = date(2025, 1, 1)
END_DATE = date(2025, 3, 31)
MIN_TEMPERATURE = -90
MAX_TEMPERATURE = 60


class Observation(NamedTuple):
    city: str
    day: date
    temperature: float


def city_from_coordinates(latitude: object, longitude: object) -> str:
    if (
        not isinstance(latitude, (int, float))
        or isinstance(latitude, bool)
        or not isinstance(longitude, (int, float))
        or isinstance(longitude, bool)
    ):
        raise ValueError("Координаты точки отсутствуют или заданы не числами")

    matches = []
    for city, (expected_latitude, expected_longitude) in CITY_COORDINATES.items():
        if (
            expected_latitude - COORDINATE_TOLERANCE
            <= latitude
            <= expected_latitude + COORDINATE_TOLERANCE
            and expected_longitude - COORDINATE_TOLERANCE
            <= longitude
            <= expected_longitude + COORDINATE_TOLERANCE
        ):
            matches.append(city)
    if len(matches) != 1:
        raise ValueError(f"Не удалось определить город по координатам {latitude}, {longitude}")
    return matches[0]


def read_observations(path: Path) -> list[Observation]:
    locations = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(locations, list):
        raise ValueError("В снимке ожидался список точек Open-Meteo")

    rows = []
    for location in locations:
        if not isinstance(location, dict):
            raise ValueError("Данные каждой точки должны быть объектом JSON")
        city = city_from_coordinates(location.get("latitude"), location.get("longitude"))
        units = location.get("daily_units")
        if (
            location.get("timezone") != "Europe/Moscow"
            or not isinstance(units, dict)
            or units.get("time") != "iso8601"
            or units.get("temperature_2m_mean") != "°C"
        ):
            raise ValueError(f"{city} — ожидались пояс Europe/Moscow, даты ISO и температура в °C")

        daily = location.get("daily")
        if not isinstance(daily, dict):
            raise ValueError(f"{city} — отсутствуют суточные данные daily")
        days = daily.get("time")
        temperatures = daily.get("temperature_2m_mean")
        if not isinstance(days, list) or not isinstance(temperatures, list):
            raise ValueError(f"{city} — ожидались массивы дат и температур")
        if len(days) != len(temperatures):
            raise ValueError(f"{city} — массивы дат и температур имеют разную длину")

        for day_value, temperature in zip(days, temperatures, strict=True):
            if not isinstance(day_value, str):
                raise ValueError(f"{city} — отсутствует дата в формате YYYY-MM-DD")
            day = date.fromisoformat(day_value)
            if day.isoformat() != day_value or not START_DATE <= day <= END_DATE:
                raise ValueError(f"{city} — дата {day_value} не соответствует формату или периоду")
            if (
                not isinstance(temperature, (int, float))
                or isinstance(temperature, bool)
                or not MIN_TEMPERATURE <= temperature <= MAX_TEMPERATURE
            ):
                raise ValueError(f"{city}, {day} — недопустимая температура {temperature!r}")
            rows.append(Observation(city, day, float(temperature)))
    return rows


def remove_duplicates(rows: list[Observation]) -> list[Observation]:
    by_key: dict[tuple[str, date], Observation] = {}
    for row in rows:
        key = (row.city, row.day)
        previous = by_key.get(key)
        if previous is None:
            by_key[key] = row
        elif previous.temperature != row.temperature:
            raise ValueError(f"{row.city}, {row.day} — разные температуры для одного ключа")

    city_order = {city: position for position, city in enumerate(CITY_COORDINATES)}
    return sorted(by_key.values(), key=lambda row: (city_order[row.city], row.day))


def check_observations(rows: list[Observation]) -> None:
    keys = {(row.city, row.day) for row in rows}
    days_in_quarter = (END_DATE - START_DATE).days + 1
    expected_keys = {
        (city, START_DATE + timedelta(days=offset))
        for city in CITY_COORDINATES
        for offset in range(days_in_quarter)
    }
    missing_keys = expected_keys - keys
    if missing_keys:
        city, day = min(missing_keys)
        raise ValueError(f"Пропущено наблюдений за квартал — {len(missing_keys)}, например {city}, {day}")

    assert len(keys) == len(rows), "После очистки остались повторяющиеся ключи"
    assert keys == expected_keys, "Ключи не соответствуют полному кварталу по трём городам"
    assert all(
        isfinite(row.temperature) and MIN_TEMPERATURE <= row.temperature <= MAX_TEMPERATURE
        for row in rows
    ), "После очистки остались некорректные температуры"


def find_outliers(rows: list[Observation]) -> set[tuple[str, date]]:
    outliers = set()
    for city in CITY_COORDINATES:
        city_rows = [row for row in rows if row.city == city]
        q1, _, q3 = quantiles([row.temperature for row in city_rows], method="inclusive")
        margin = 1.5 * (q3 - q1)
        for row in city_rows:
            if row.temperature < q1 - margin or row.temperature > q3 + margin:
                outliers.add((row.city, row.day))
    return outliers


def write_clean_csv(path: Path, rows: list[Observation], outliers: set[tuple[str, date]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(["city", "date", "temperature_2m_mean", "below_zero", "is_outlier"])
        for row in rows:
            writer.writerow([
                row.city,
                row.day,
                row.temperature,
                int(row.temperature < 0),
                int((row.city, row.day) in outliers),
            ])


def write_journal(path: Path, raw_count: int, clean_count: int, outlier_count: int) -> None:
    rules = [
        (
            "city, координаты",
            "Определить город по координатам с допуском 0,1° по каждой оси",
            "Координаты ячейки сетки Open-Meteo могут отличаться от запрошенных",
            raw_count, raw_count,
            "Снимок с координатами вне допуска требует отдельной проверки",
            "Все точки сопоставились ровно с одним городом",
        ),
        (
            "city, date, temperature_2m_mean",
            "Проверить обязательные поля и равенство длин массивов",
            "Без пары дата и температура день нельзя учесть в числе дней ниже нуля",
            raw_count, raw_count,
            "При неполных данных запуск прерывается до записи результатов",
            "Пропусков в полях и расхождений длин нет",
        ),
        (
            "date, daily_units.time, timezone",
            "Прочитать даты YYYY-MM-DD и проверить квартал и пояс Europe/Moscow",
            "Для сравнения нужны одинаковый период и границы суток по Москве",
            raw_count, raw_count,
            "Корректные даты другого периода или формата требуют отдельного правила",
            "Некорректных дат и метаданных времени нет",
        ),
        (
            "temperature_2m_mean, daily_units.temperature_2m_mean",
            "Принять только числа от −90 до 60 включительно и единицу °C",
            "Широкий диапазон выявляет грубые ошибки и допускает редкие температуры",
            raw_count, raw_count,
            "Значение за пределами диапазона требует проверки источника",
            "Недопустимых температур и расхождений единиц нет",
        ),
        (
            "city, date, temperature_2m_mean",
            "Свернуть одинаковые записи и остановиться при разных температурах для одного ключа",
            "Каждый город и день должны участвовать в подсчёте один раз",
            raw_count, clean_count,
            "Число копий хранится в журнале, исходный снимок сохраняется",
            f"Удалено одинаковых копий — {raw_count - clean_count}, конфликтов нет",
        ),
        (
            "city, date",
            "Проверить все дни квартала для каждого города",
            "Сравнение опирается на одинаковое число дней в каждом городе",
            clean_count, clean_count,
            "При неполном покрытии запуск прерывается до записи результатов",
            "Все ключи уникальны, по 90 дней на город",
        ),
        (
            "temperature_2m_mean, is_outlier",
            "По каждому городу рассчитать квартили методом inclusive и отметить температуры "
            "за пределами от Q1 − 1,5 × IQR до Q3 + 1,5 × IQR",
            "Редкие значения могут отражать настоящую погоду",
            clean_count, clean_count,
            "Строки сохранены. Флаг показывает статистическую редкость в пределах квартала",
            f"Помечено наблюдений — {outlier_count}",
        ),
        (
            "temperature_2m_mean, below_zero",
            "Присвоить 1 при температуре строго ниже 0 °C и 0 в остальных случаях",
            "Флаг позволяет подсчитать дни со среднесуточной температурой ниже нуля",
            clean_count, clean_count,
            "Суточное среднее не показывает температуру в отдельные часы",
            "Флаг рассчитан для каждой строки",
        ),
    ]
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([
            "Поле", "Правило", "Почему подходит", "Строк до", "Строк после",
            "Что могли потерять", "Результат проверки",
        ])
        writer.writerows(rules)


def main() -> None:
    raw_rows = read_observations(RAW_PATH)
    rows = remove_duplicates(raw_rows)
    check_observations(rows)
    outliers = find_outliers(rows)

    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    clean = PROCESSED_DIR / "clean.csv"
    journal = PROCESSED_DIR / "cleaning_journal.csv"
    for target in (clean, journal):
        if target.exists() and not target.is_file():
            raise ValueError(f"Вместо файла обнаружен другой объект — {target}")

    # Сначала полностью записываем оба файла во временный каталог.
    with TemporaryDirectory(dir=PROCESSED_DIR) as temp:
        staging = Path(temp)
        write_clean_csv(staging / clean.name, rows, outliers)
        write_journal(staging / journal.name, len(raw_rows), len(rows), len(outliers))
        for target in (clean, journal):
            (staging / target.name).replace(target)

    print(f"Строк в снимке — {len(raw_rows)}, после очистки — {len(rows)}.")
    print(f"Удалено дубликатов — {len(raw_rows) - len(rows)}, отмечено выбросов — {len(outliers)}.")
    print("Дни со среднесуточной температурой ниже 0 °C")
    for city in CITY_COORDINATES:
        days_below_zero = sum(row.city == city and row.temperature < 0 for row in rows)
        print(f"{city} — {days_below_zero}")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, AssertionError) as error:
        raise SystemExit(f"Ошибка очистки — {error}") from error
