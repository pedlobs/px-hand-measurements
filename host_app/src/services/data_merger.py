"""Consolidate only the selected workbook into its own CSV."""

from pathlib import Path
from typing import ClassVar
import pandas as pd
from src.config import LoggingConfig


class DataMergerService:
    REQUIRED_COLS: ClassVar[tuple[str, ...]] = (
        "Name", "DOB", "Age", "Movement", "Finger", "Sensor Position",
        "C0", "C1", "C2", "C3",
    )
    OUTPUT_COLS: ClassVar[tuple[str, ...]] = (
        "Movement", "Finger", "Sensor Position", "Phalange", "Avg", "Min", "Max",
    )

    def __init__(self, config: LoggingConfig) -> None:
        self._config = config

    def merge_workbook(self, file_path: Path) -> Path:
        df = pd.read_excel(file_path, dtype={"Name": str, "DOB": str, "Age": str})
        df.columns = df.columns.str.strip()
        missing = [col for col in self.REQUIRED_COLS if col not in df]
        if missing:
            raise ValueError(f"Missing columns: {', '.join(missing)}")
        if df.empty:
            raise ValueError("No samples saved.")
        metadata = df[["Name", "DOB", "Age"]].drop_duplicates()
        if len(metadata) != 1 or metadata.isna().any().any():
            raise ValueError("Inconsistent or missing patient metadata.")

        for col in ("C0", "C1", "C2", "C3"):
            df[col] = pd.to_numeric(df[col], errors="coerce")
        results = []
        keys = ["Movement", "Finger", "Sensor Position"]
        if df[keys].isna().any().any():
            raise ValueError("Missing movement, finger or sensor position.")
        for (movement, finger, position), group in df.groupby(keys):
            sensor_map = (
                {"-": "C3"} if self._config.uses_single_sensor(movement)
                else {1: "C0", 2: "C1", 3: "C2"}
            )
            for phalange, sensor in sensor_map.items():
                vals = group[sensor].dropna()
                if not vals.empty:
                    results.append({
                        "Movement": movement, "Finger": finger,
                        "Sensor Position": position, "Phalange": phalange,
                        "Avg": f"{vals.mean():.2f}", "Min": f"{vals.min():.2f}",
                        "Max": f"{vals.max():.2f}",
                    })

        if not results:
            raise ValueError("No valid numeric rows found.")
        result_df = pd.DataFrame(results, columns=list(self.OUTPUT_COLS))
        out_path = file_path.with_name(f"{file_path.stem}_merged.csv")
        with out_path.open("w", encoding="utf-8-sig", newline="") as file:
            metadata.to_csv(file, sep=";", index=False)
            file.write("\n")
            result_df.to_csv(file, sep=";", index=False)
        return out_path
