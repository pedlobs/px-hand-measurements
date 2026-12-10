"""Continuous telemetry capture and workbook persistence."""

from datetime import datetime
from pathlib import Path
from enum import Enum
from collections.abc import Callable
import threading
import tempfile
from typing import ClassVar

from openpyxl import Workbook, load_workbook

from src.config import LoggingConfig
from src.models.telemetry import HandTelemetry, TrialMetadata


class CaptureState(str, Enum):
    IDLE = "idle"
    RECORDING = "recording"
    PAUSED = "paused"
    SAVING = "saving"


class DataLoggerService:
    HEADERS: ClassVar[tuple[str, ...]] = (
        "Timestamp", "Name", "DOB", "Age", "Description",
        "Movement", "Finger", "Sensor Position", "C0", "C1", "C2", "C3",
    )

    def __init__(self, config: LoggingConfig) -> None:
        self._config = config
        self._current_file: Path | None = None
        self._lock = threading.Lock()
        self._state = CaptureState.IDLE
        self._metadata: TrialMetadata | None = None
        self._patient: tuple[str, str, str] | None = None
        self._rows: list[list[object]] = []
        self._saved_count = 0

    @property
    def current_file(self) -> Path | None:
        return self._current_file

    @property
    def state(self) -> CaptureState:
        with self._lock:
            return self._state

    @property
    def is_capturing(self) -> bool:
        return self.state != CaptureState.IDLE

    @property
    def sample_count(self) -> int:
        with self._lock:
            return len(self._rows)

    @property
    def has_saved_samples(self) -> bool:
        with self._lock:
            return self._saved_count > 0

    def create_session_workbook(self, target_dir: Path | None = None) -> Path:
        with self._lock:
            if self._state != CaptureState.IDLE:
                raise RuntimeError("Stop the capture before creating a workbook.")
            base_dir = target_dir or Path(self._config.data_dir)
            base_dir.mkdir(parents=True, exist_ok=True)
            filename = f"hand_measurements_{datetime.now():%Y%m%d_%H%M%S_%f}.xlsx"
            file_path = base_dir / filename
            wb = Workbook()
            try:
                wb.active.append(self.HEADERS)
                wb.save(file_path)
            finally:
                wb.close()
            self._current_file = file_path
            self._patient = None
            self._saved_count = 0
            return file_path

    def start_capture(self, metadata: TrialMetadata) -> None:
        with self._lock:
            if self._state != CaptureState.IDLE:
                raise RuntimeError("A capture is already in progress.")
            if self._current_file is None or not self._current_file.is_file():
                raise RuntimeError("Create a workbook first.")
            patient = (metadata.name, metadata.dob, metadata.age)
            if not all(value.strip() for value in patient):
                raise ValueError("Name, DOB and Age are required.")
            if self._patient is not None and patient != self._patient:
                raise ValueError("Create a new workbook for a different patient.")
            self._metadata = metadata
            self._rows = []
            self._state = CaptureState.RECORDING

    def pause_capture(self) -> None:
        with self._lock:
            if self._state == CaptureState.RECORDING:
                self._state = CaptureState.PAUSED

    def resume_capture(self) -> None:
        with self._lock:
            if self._state == CaptureState.PAUSED:
                self._state = CaptureState.RECORDING

    def record_sample(self, sample: HandTelemetry) -> None:
        """Called once per received sample, independently of UI refresh."""
        with self._lock:
            meta = self._metadata
            if self._state != CaptureState.RECORDING or meta is None:
                return
            if len(sample.sensors) < 4:
                return
            c0, c1, c2, c3 = sample.sensors[:4]
            sensors = (
                ["-", "-", "-", c3] if self._config.uses_single_sensor(meta.movement)
                else [c0, c1, c2, "-"]
            )
            self._rows.append([
                datetime.fromtimestamp(sample.timestamp).isoformat(),
                meta.name, meta.dob, meta.age, meta.description,
                meta.movement, meta.finger, meta.sensor_position, *sensors,
            ])

    def stop_capture(self, on_complete: Callable[[bool, str], None]) -> None:
        """Freeze recording and save in a worker; completion runs off the UI thread."""
        with self._lock:
            if self._state not in (CaptureState.RECORDING, CaptureState.PAUSED):
                raise RuntimeError("No capture to stop.")
            path = self._current_file
            rows = self._rows
            self._state = CaptureState.SAVING

        threading.Thread(
            target=self._save_capture, args=(path, rows, on_complete), daemon=True,
        ).start()

    def _save_capture(self, path, rows, on_complete) -> None:
        temp_path = None
        try:
            if path is None:
                raise RuntimeError("No active workbook.")
            if rows:
                wb = load_workbook(path)
                try:
                    ws = wb.active
                    if tuple(cell.value for cell in ws[1]) != self.HEADERS:
                        raise ValueError("Workbook schema is outdated. Create a new workbook.")
                    for row in rows:
                        ws.append(row)
                    # Replace only after a successful save, preserving the original on failure.
                    with tempfile.NamedTemporaryFile(
                        suffix=".xlsx", dir=path.parent, delete=False
                    ) as temp:
                        temp_path = Path(temp.name)
                    wb.save(temp_path)
                    temp_path.replace(path)
                finally:
                    wb.close()
            with self._lock:
                if rows:
                    self._patient = tuple(str(v) for v in rows[0][1:4])
                    self._saved_count += len(rows)
                self._rows = []
                self._metadata = None
                self._state = CaptureState.IDLE
        except Exception as exc:
            with self._lock:
                self._state = CaptureState.PAUSED
            on_complete(False, f"Save failed: {exc}. Samples retained; try Stop again.")
        else:
            on_complete(True, f"Capture stopped ({len(rows)} samples saved).")
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass
