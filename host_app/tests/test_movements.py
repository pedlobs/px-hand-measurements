import pandas as pd
import pytest

from src.config import LoggingConfig
from src.models.telemetry import HandTelemetry, TrialMetadata
from src.services.data_logger import DataLoggerService
from src.services.data_merger import DataMergerService


@pytest.mark.parametrize("movement", LoggingConfig().movements)
def test_capture_then_merge(tmp_path, movement):
    config = LoggingConfig(capture_samples=2, capture_interval_s=0)
    logger = DataLoggerService(config)
    logger.create_session_workbook(tmp_path)
    metadata = TrialMetadata("Teste", "2000-01-01", "26", "", movement, "Index")
    sample = HandTelemetry(sensors=[100, 200, 300, 400])
    results = []

    # Chamada direta (sem thread), para o teste ser determinístico
    logger._capture_worker(
        metadata, lambda: sample, None, lambda ok, msg: results.append(ok)
    )
    assert results == [True]

    ok, message, _ = DataMergerService(config).merge_directory(tmp_path)
    assert ok, message

    merged = pd.read_csv(tmp_path / config.merged_output_filename, sep=";")
    expected = [400] if movement in ("Push", "Pull") else [100, 200, 300]
    assert merged["Avg"].tolist() == expected
