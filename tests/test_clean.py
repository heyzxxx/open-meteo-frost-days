# Тесты подготовлены с помощью OpenAI Codex.
import csv
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = "open_meteo_20261215_200648_406301.json"


class CleaningTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name)
        (self.project / "src").mkdir()
        shutil.copy(ROOT / "src/clean.py", self.project / "src")
        self.raw = self.project / "data/raw" / SNAPSHOT
        self.raw.parent.mkdir(parents=True)
        shutil.copy(ROOT / "data/raw" / SNAPSHOT, self.raw)
        self.output = self.project / "data/processed"
        self.locations = json.loads(self.raw.read_text(encoding="utf-8"))

    def run_clean(self):
        return subprocess.run(
            [sys.executable, "src/clean.py"], cwd=self.project,
            capture_output=True, text=True, timeout=10,
        )

    def save_test_data(self):
        self.raw.write_text(json.dumps(self.locations), encoding="utf-8")

    def test_snapshot_and_repeat_run(self):
        original = self.raw.read_bytes()
        run = self.run_clean()
        self.assertEqual(run.returncode, 0, run.stderr)
        clean = self.output / "clean.csv"
        journal = self.output / "cleaning_journal.csv"
        with clean.open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
        self.assertEqual(len(rows), 270)
        by_key = {(row["city"], row["date"]): row for row in rows}
        self.assertEqual(len(by_key), 270)
        self.assertEqual(by_key["Казань", "2025-01-30"]["below_zero"], "0")
        self.assertEqual(by_key["Санкт-Петербург", "2025-02-17"]["is_outlier"], "1")
        for city, expected in [("Москва", 53), ("Санкт-Петербург", 55), ("Казань", 68)]:
            count = sum(int(row["below_zero"]) for row in rows if row["city"] == city)
            self.assertEqual(count, expected)

        first = clean.read_bytes(), journal.read_bytes()
        repeat = self.run_clean()
        self.assertEqual(repeat.returncode, 0, repeat.stderr)
        self.assertEqual(first, (clean.read_bytes(), journal.read_bytes()))
        self.assertEqual(self.raw.read_bytes(), original)

    def test_identical_duplicate(self):
        daily = self.locations[0]["daily"]
        for values in daily.values():
            values.append(values[0])
        self.save_test_data()
        run = self.run_clean()
        self.assertEqual(run.returncode, 0, run.stderr)
        with (self.output / "cleaning_journal.csv").open(encoding="utf-8", newline="") as file:
            changes = [(r["Строк до"], r["Строк после"]) for r in csv.DictReader(file)
                       if r["Строк до"] != r["Строк после"]]
        self.assertEqual(changes, [("271", "270")])

    def test_conflicting_duplicate(self):
        daily = self.locations[0]["daily"]
        daily["time"].append(daily["time"][0])
        temperatures = daily["temperature_2m_mean"]
        temperatures.append(temperatures[0] + 1)
        self.save_test_data()
        run = self.run_clean()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("разные температуры", run.stderr)
        self.assertFalse(self.output.exists())

    def test_missing_temperature(self):
        self.locations[0]["daily"]["temperature_2m_mean"][0] = None
        self.save_test_data()
        run = self.run_clean()
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("недопустимая температура", run.stderr)
        self.assertFalse(self.output.exists())
