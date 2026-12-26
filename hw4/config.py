"""Среднесуточная температура по городам за первый квартал 2025 года."""
# Шаблон преподавателя адаптирован с помощью OpenAI Codex.
import os

# Готовая таблица из ДЗ 3. Flask только читает её при запуске.
CSV_PATH = os.getenv("DATA_FILE", "data/clean.csv")
X_COLUMN = "date"
Y_COLUMN = "temperature_2m_mean"
FILTER_COLUMN = "city"

# В режиме all на графике видны три отдельные линии.
FILTER_OPTIONS = {
    "all": "Все города",
    "Москва": "Москва",
    "Санкт-Петербург": "Санкт-Петербург",
    "Казань": "Казань",
}
DEFAULT_FILTER = "all"

CHART_TYPE = "line"
X_IS_DATE = True
# На каждую пару (город, дата) приходится одно значение, поэтому среднее равно ему.
AGGREGATION = "mean"

PAGE_TITLE = "Среднесуточная температура"
PAGE_SUBTITLE = "Москва, Санкт-Петербург и Казань · 1 января — 31 марта 2025 года"
FILTER_LABEL = "Выберите город"
X_LABEL = "Дата"
Y_LABEL = "Температура воздуха, °C"
SOURCE_NOTE = "Open-Meteo · ERA5-Land (ECMWF) · CC BY 4.0"
