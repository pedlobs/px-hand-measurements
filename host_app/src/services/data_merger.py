
"""Dataset consolidation service."""

from pathlib import Path
import pandas as pd
from typing import ClassVar
from src.config import LoggingConfig


class DataMergerService:
    REQUIRED_COLS: ClassVar[tuple[str, ...]] = (
        "Name",
        "DOB",
        "Age",
        "Movement",
        "Finger",
        "Sensor Position",
        "C0",
        "C1",
        "C2",
        "C3",
    )

    OUTPUT_COLS: ClassVar[tuple[str, ...]] = (
        "Movement",
        "Finger",
        "Sensor Position",
        "Phalange",
        "Avg",
        "Min",
        "Max",
    )

    def __init__(self, config: LoggingConfig) -> None:
        self._config: LoggingConfig = config

    def merge_directory(
        self,
        folder_path: Path | None = None,
    ) -> tuple[bool, str, int]:
        """
        Generates an individual CSV for each Excel workbook.
        """
        target_dir = folder_path or Path(self._config.data_dir)

        if not target_dir.is_dir():
            return False, f"Directory '{target_dir}' not found.", 0

        file_count = 0
        errors: list[str] = []

        for file in sorted(target_dir.iterdir()):
            if (
                not file.is_file()
                or file.suffix.lower() not in (".xlsx", ".xls")
                or file.name.startswith("~$")
            ):
                continue

            try:
                self.merge_workbook(file)
                file_count += 1

            except Exception as exc:
                errors.append(f"{file.name}: {exc}")

        if file_count == 0:
            message = "No valid workbook was processed."

            if errors:
                message += "\n\n" + "\n".join(errors)

            return False, message, 0

        message = f"{file_count} merged CSV file(s) generated."

        if errors:
            message += "\n\nSkipped workbooks:\n"
            message += "\n".join(errors)

        return not errors, message, file_count

    def merge_workbook(self, file_path: Path) -> Path:
        """
        Computes statistics for a single workbook and
        exports its metadata and results to a CSV file.
        """
        df = pd.read_excel(file_path)
        df.columns = df.columns.str.strip()

        # Validate required columns
        missing_cols = [
            col for col in self.REQUIRED_COLS
            if col not in df.columns
        ]

        if missing_cols:
            raise ValueError(f"Missing columns: {missing_cols}")

        # Extract patient metadata
        metadata = df[["Name", "DOB", "Age"]].drop_duplicates()

        if len(metadata) != 1:
            raise ValueError("Inconsistent patient metadata.")

        # Convert sensor values to numeric
        for col in ("C0", "C1", "C2", "C3"):
            df[col] = pd.to_numeric(df[col], errors="coerce")

        results: list[dict[str, object]] = []

        grouped = df.groupby([
            "Movement",
            "Finger",
            "Sensor Position",
        ])

        for (movement, finger, sensor_position), group in grouped:

            mvmt_check = str(movement).strip().lower()

            if mvmt_check in ("push", "pull"):
                sensor_map = {"-": "C3"}
            else:
                sensor_map = {1: "C0", 2: "C1", 3: "C2"}

            for phalange, col_name in sensor_map.items():

                vals = group[col_name].dropna()

                if vals.empty:
                    continue

                results.append({
                    "Movement": movement,
                    "Finger": finger,
                    "Sensor Position": sensor_position,
                    "Phalange": phalange,
                    "Avg": f"{vals.mean():.2f}",
                    "Min": f"{vals.min():.2f}",
                    "Max": f"{vals.max():.2f}",
                })

        if not results:
            raise ValueError("No valid numeric rows found.")

        result_df = pd.DataFrame(
            results,
            columns=list(self.OUTPUT_COLS),
        )

        # Generate output filename
        out_path = file_path.with_name(
            f"{file_path.stem}_merged.csv"
        )

        # Export metadata and measurements
        with open(
            out_path,
            "w",
            encoding="utf-8-sig",
            newline="",
        ) as file:

            metadata.to_csv(file, sep=";", index=False)
            file.write("\n")
            result_df.to_csv(file, sep=";", index=False)

        return out_path
