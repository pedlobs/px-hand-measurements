import csv
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from openpyxl import load_workbook

from src.config import LoggingConfig
from src.models.telemetry import HandTelemetry, TrialMetadata
from src.services.data_logger import CaptureState, DataLoggerService
from src.services.data_merger import DataMergerService


class CaptureTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.config = LoggingConfig(data_dir=str(self.directory))
        self.logger = DataLoggerService(self.config)

    def metadata(self, movement="Dorsal", position="Dorsal", name="Test Subject"):
        return TrialMetadata(name, "2000-01-01", "26", "test",
                             movement, "Index", position)

    def sample(self, value):
        self.logger.record_sample(HandTelemetry(sensors=[value, value+1, value+2, value+3]))

    def stop(self):
        event = threading.Event()
        result = []
        def complete(ok, msg):
            result.append((ok, msg))
            event.set()
        self.logger.stop_capture(complete)
        self.assertTrue(event.wait(5))
        return result[0]

    def read_rows(self, path):
        wb = load_workbook(path, read_only=True)
        try:
            return list(wb.active.values)
        finally:
            wb.close()

    def test_play_pause_resume_stop_and_active_merge(self):
        old = self.logger.create_session_workbook()
        self.logger.start_capture(self.metadata())
        self.sample(50)
        self.assertTrue(self.stop()[0])

        active = self.logger.create_session_workbook()
        self.assertFalse(self.logger.has_saved_samples)
        self.sample(1000)  # idle: ignored
        self.logger.start_capture(self.metadata())
        self.sample(100)
        self.logger.pause_capture()
        self.assertEqual(self.logger.state, CaptureState.PAUSED)
        self.sample(1000)  # paused: ignored
        with self.assertRaises(RuntimeError):
            self.logger.create_session_workbook()
        self.logger.resume_capture()
        self.sample(120)
        self.assertTrue(self.stop()[0])
        self.assertTrue(self.logger.has_saved_samples)
        self.sample(1000)  # stopped: ignored

        self.logger.start_capture(self.metadata("Push", "Volar"))
        self.sample(300)
        self.logger.pause_capture()
        self.assertTrue(self.stop()[0])  # stopping while paused also saves data
        self.logger.start_capture(self.metadata(position="Volar"))
        self.sample(200)
        self.assertTrue(self.stop()[0])

        rows = self.read_rows(active)
        self.assertEqual(len(rows), 5)
        self.assertEqual(rows[1][-4:], (100, 101, 102, "-"))
        self.assertEqual(rows[2][-4:], (120, 121, 122, "-"))
        self.assertEqual(rows[3][-4:], ("-", "-", "-", 303))

        result = DataMergerService(self.config).merge_workbook(active)
        self.assertEqual(list(self.directory.glob("*.csv")), [result])
        self.assertFalse(old.with_name(old.stem + "_merged.csv").exists())
        with result.open(encoding="utf-8-sig") as file:
            metadata = list(csv.reader([next(file), next(file)], delimiter=";"))
            self.assertEqual(metadata[1], ["Test Subject", "2000-01-01", "26"])
            next(file)
            data = list(csv.DictReader(file, delimiter=";"))
        self.assertEqual(len(data), 7)
        row = next(r for r in data if r["Movement"] == "Dorsal"
                   and r["Sensor Position"] == "Dorsal" and r["Phalange"] == "1")
        self.assertEqual((row["Avg"], row["Min"], row["Max"]), ("110.00", "100.00", "120.00"))
        with self.assertRaises(ValueError):
            self.logger.start_capture(self.metadata(name="Different Subject"))

    def test_failure_retains_samples_and_can_retry(self):
        path = self.logger.create_session_workbook()
        self.logger.start_capture(self.metadata())
        self.sample(10)
        with patch("src.services.data_logger.load_workbook", side_effect=PermissionError("locked")):
            self.assertFalse(self.stop()[0])
        self.assertEqual(self.logger.state, CaptureState.PAUSED)
        self.assertEqual(self.logger.sample_count, 1)
        self.assertFalse(self.logger.has_saved_samples)
        self.assertTrue(self.stop()[0])
        self.assertEqual(len(self.read_rows(path)), 2)

    def test_no_samples_no_merge(self):
        path = self.logger.create_session_workbook()
        self.logger.start_capture(self.metadata())
        self.assertTrue(self.stop()[0])
        self.assertFalse(self.logger.has_saved_samples)
        with self.assertRaises(ValueError):
            DataMergerService(self.config).merge_workbook(path)


if __name__ == "__main__":
    unittest.main()
