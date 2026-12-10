import threading
import time

import pandas as pd
import pytest

from src.config import LoggingConfig
from src.models.telemetry import HandTelemetry, TrialMetadata
from src.services.data_logger import DataLoggerService
from src.services.data_merger import DataMergerService

SENSORS = [100, 200, 300, 400]


def _run_capture(logger, metadata, n_fresh, stale=()):
    """Starts a capture, feeds samples AFTER the start and waits for completion.

    HandTelemetry stamps itself at creation time, and the logger discards
    samples older than the capture start. Fresh samples must therefore be
    created after start_capture(); `stale` holds samples created before it.
    """
    done = threading.Event()
    results: list[tuple[bool, str]] = []

    def on_complete(ok, message):
        results.append((ok, message))
        done.set()

    assert logger.start_capture(metadata, on_complete=on_complete)
    for sample in stale:
        logger.feed(sample)
    for _ in range(n_fresh):
        logger.feed(HandTelemetry(sensors=list(SENSORS)))
    assert done.wait(timeout=5)
    return results[0]


@pytest.mark.parametrize("movement", LoggingConfig().movements)
def test_capture_then_merge(tmp_path, movement):
    config = LoggingConfig(capture_samples=2)
    logger = DataLoggerService(config)
    logger.create_session_workbook(tmp_path)
    metadata = TrialMetadata("Teste", "2000-01-01", "26", "", movement, "Index")

    ok, message = _run_capture(logger, metadata, n_fresh=2)
    assert ok, message

    ok, message, _ = DataMergerService(config).merge_directory(tmp_path)
    assert ok, message

    merged = pd.read_csv(tmp_path / config.merged_output_filename, sep=";")
    expected = [400] if movement in ("Push", "Pull") else [100, 200, 300]
    assert merged["Avg"].tolist() == expected


def test_capture_without_data_fails(tmp_path):
    logger = DataLoggerService(LoggingConfig(sample_timeout_s=0.05))
    logger.create_session_workbook(tmp_path)
    metadata = TrialMetadata("Teste", "2000-01-01", "26", "", "Push", "Index")

    ok, message = _run_capture(logger, metadata, n_fresh=0)
    assert not ok
    assert "No new data" in message


def test_samples_older_than_capture_start_are_ignored(tmp_path):
    config = LoggingConfig(capture_samples=1)
    logger = DataLoggerService(config)
    logger.create_session_workbook(tmp_path)
    metadata = TrialMetadata("Teste", "2000-01-01", "26", "", "Dorsal", "Index")

    stale = [HandTelemetry(sensors=[1, 1, 1, 1])]
    time.sleep(0.01)  # guarantees stale.timestamp < capture start

    ok, message = _run_capture(logger, metadata, n_fresh=1, stale=stale)
    assert ok, message

    ok, message, _ = DataMergerService(config).merge_directory(tmp_path)
    assert ok, message

    merged = pd.read_csv(tmp_path / config.merged_output_filename, sep=";")
    # If the stale sample had been saved, Avg would be [1, 1, 1].
    assert merged["Avg"].tolist() == [100, 200, 300]
