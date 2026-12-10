"""Asynchronous .xlsx Data Logger service for legacy trial schema."""

from datetime import datetime
from pathlib import Path
import queue
import threading
import time
from collections.abc import Callable
from typing import ClassVar

from openpyxl import Workbook, load_workbook

from src.config import LoggingConfig
from src.models.telemetry import HandTelemetry, TrialMetadata


class DataLoggerService:
    HEADERS: ClassVar[tuple[str, ...]] = (
        "Timestamp", "Name", "DOB", "Age", "Description",
        "Movement", "Finger", "C0", "C1", "C2", "C3",
    )

    def __init__(self, config: LoggingConfig) -> None:
        self._config: LoggingConfig = config
        self._current_file: Path | None = None
        self._lock: threading.Lock = threading.Lock()
        self._is_capturing: bool = False
        self._samples: queue.Queue[HandTelemetry] = queue.Queue()

    @property
    def current_file(self) -> Path | None:
        return self._current_file

    @property
    def is_capturing(self) -> bool:
        return self._is_capturing

    def create_session_workbook(self, target_dir: Path | None = None) -> Path:
        base_dir = target_dir or Path(self._config.data_dir)
        base_dir.mkdir(parents=True, exist_ok=True)

        filename = f"hand_measurements_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"
        file_path = base_dir / filename

        wb = Workbook()
        ws = wb.active
        ws.append(self.HEADERS)
        wb.save(file_path)

        with self._lock:
            self._current_file = file_path
        return file_path

    def feed(self, sample: HandTelemetry) -> None:
        """Receives every new sample; ignored when no capture is running."""
        if self._is_capturing:
            self._samples.put(sample)

    def start_capture(
        self,
        metadata: TrialMetadata,
        on_progress: Callable[[int, int], None] | None = None,
        on_complete: Callable[[bool, str], None] | None = None,
    ) -> bool:
        path = self._current_file
        error = None
        if path is None or not path.exists():
            error = "Create an Excel file before starting capture."
        elif self._is_capturing:
            error = "A capture is already running."
        if error:
            if on_complete:
                on_complete(False, error)
            return False

        self._samples = queue.Queue()  # discards leftovers from earlier captures
        started_at = time.time()
        self._is_capturing = True
        threading.Thread(
            target=self._capture_worker,
            args=(metadata, path, started_at, on_progress, on_complete),
            daemon=True,
        ).start()
        return True

    def _capture_worker(
        self,
        metadata: TrialMetadata,
        path: Path,
        started_at: float,
        on_progress: Callable[[int, int], None] | None,
        on_complete: Callable[[bool, str], None] | None,
    ) -> None:
        total = self._config.capture_samples
        rows: list[list[object]] = []
        try:
            while len(rows) < total:
                sample = self._samples.get(timeout=self._config.sample_timeout_s)
                if sample.timestamp < started_at:
                    continue  # arrived before the click

                c0, c1, c2, c3 = sample.sensors[:4]
                if self._config.uses_force_sensor(metadata.movement):
                    sensor_cols = ["-", "-", "-", c3]
                else:
                    sensor_cols = [c0, c1, c2, "-"]

                rows.append([
                    datetime.fromtimestamp(sample.timestamp).isoformat(),
                    metadata.name, metadata.dob, metadata.age,
                    metadata.description, metadata.movement, metadata.finger,
                    *sensor_cols,
                ])
                if on_progress:
                    on_progress(len(rows), total)

            with self._lock:
                wb = load_workbook(path)
                ws = wb.active
                for row in rows:
                    ws.append(row)
                wb.save(path)
            ok, message = True, f"Capture finished ({total} samples saved)."
        except queue.Empty:
            ok = False
            message = f"No new data: capture aborted at {len(rows)}/{total}. Nothing saved."
        except Exception as exc:
            ok, message = False, f"Error in capture: {exc}"

        self._is_capturing = False
        if on_complete:
            on_complete(ok, message)
