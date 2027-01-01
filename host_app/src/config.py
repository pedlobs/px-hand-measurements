"""Global configuration module for the PX-HAND Host Application"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SerialConfig:
    default_baudrate: int = 115200
    baudrate_options: tuple[int, ...] = (
        9600,
        19200,
        38400,
        57600,
        115200,
        230400,
        460800,
        921600,
    )
    timeout_s: float = 0.1


@dataclass(frozen=True)
class BleConfig:
    device_name: str = "HAND_SENSOR"
    service_uuid: str = "00000000-cc7a-482a-984a-7f2ed5b3e58f"
    force_char_uuid: str = "00000000-8e22-4541-9d4c-21edae82ed19"
    scan_timeout_s: float = 5.0
    payload_size_bytes: int = 240
    struct_format: str = "<120H"


@dataclass(frozen=True)
class HardwareConfig:
    num_sensors: int = 4
    num_leds: int = 4
    adc_max_value: int = 4095
    led_threshold_default: int = 2048


@dataclass(frozen=True)
class LoggingConfig:
    data_dir: str = "data"
    movements: tuple[str, ...] = (
        "Lateral Ulnar",
        "Lateral Radial",
        "Dorsal",
        "Volar",
        "Rotacional",
        "Push",
        "Pull",
    )
    fingers: tuple[str, ...] = ("Thumb", "Index", "Middle", "Ring", "Pinky")
    sensor_positions: tuple[str, ...] = (
        "Lateral Ulnar",
        "Lateral Radial",
        "Dorsal",
        "Volar",
        "Push",
        "Pull",
    )

    single_sensor_movements: tuple[str, ...] = ("Push", "Pull")

    def uses_single_sensor(self, movement: str) -> bool:
        return movement.strip().casefold() in {
            m.casefold() for m in self.single_sensor_movements
        }


@dataclass(frozen=True)
class UIConfig:
    title: str = "PX-HAND | Telemetry & Control Monitor"
    geometry: str = "720x480"
    refresh_rate_ms: int = 30
    graph_window_s: float = 10.0
    graph_max_points: int = 2000
    graph_refresh_ms: int = 100


@dataclass(frozen=True)
class AppConfig:
    ui: UIConfig = field(default_factory=UIConfig)
    serial: SerialConfig = field(default_factory=SerialConfig)
    hardware: HardwareConfig = field(default_factory=HardwareConfig)
    logging: LoggingConfig = field(default_factory=LoggingConfig)
    ble: BleConfig = field(default_factory=BleConfig)
