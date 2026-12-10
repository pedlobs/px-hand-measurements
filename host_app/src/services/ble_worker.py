"""BLE communication service for communication with STM32WB55"""

import asyncio
import queue
import struct
import threading
from collections.abc import Callable
from typing import cast
import logging

from bleak import BleakClient, BleakScanner
from bleak.backends.characteristic import BleakGATTCharacteristic
from bleak.exc import BleakError

from src.config import BleConfig, HardwareConfig
from src.models.telemetry import HandTelemetry


logger = logging.getLogger(__name__)


class BleWorker:
    """Manages the BLE connection and notifications from STM32WB55"""

    def __init__(
        self,
        data_queue: queue.Queue[HandTelemetry],
        ble_config: BleConfig | None = None,
        hw_config: HardwareConfig | None = None,
        on_status_change: Callable[[bool, str], None] | None = None,
        on_sample: Callable[[HandTelemetry], None] | None = None,
    ) -> None:
        self._on_sample = on_sample
        self.data_queue: queue.Queue[HandTelemetry] = data_queue
        self._ble_config: BleConfig = ble_config or BleConfig()
        self._hw_config: HardwareConfig = hw_config or HardwareConfig()
        self._on_status_change: Callable[[bool, str], None] | None = on_status_change
        self._running: bool = False
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._stop_event: asyncio.Event | None = None
        self._client: BleakClient | None = None

    @property
    def is_connected(self) -> bool:
        return bool(self._client and self._client.is_connected)

    @staticmethod
    def scan_devices(timeout: float = 5.0) -> list[tuple[str, str]]:
        """
        Synchronous helper to list nearby BLE devices as (name, address) tuples.
        Can be called from a background thread to populate a UI combobox.
        """

        async def _scan() -> list[tuple[str, str]]:
            devices = await BleakScanner.discover(timeout=timeout)
            return [(d.name or "Unknown", d.address) for d in devices if d.name]

        return asyncio.run(_scan())

    def connect(self, address_or_name: str | None = None) -> None:
        """Starts the background BLE thread and connects to STM32WB55"""
        self.disconnect()
        target = address_or_name or self._ble_config.device_name
        self._running = True
        self._thread = threading.Thread(
            target=self._run_async_loop,
            args=(target,),
            daemon=True,
        )
        self._thread.start()

    def disconnect(self) -> None:
        """Signals the async loop to stop and closes the BLE connection safely"""
        self._running = False
        if self._loop and self._stop_event and self._loop.is_running():
            _ = self._loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None
        self._loop = None
        self._client = None

    def read_once(self) -> bool:
        """Triggers an explicit GATT READ on the Force_Data characteristic"""
        if not (self._loop and self._loop.is_running() and self.is_connected):
            return False

        _ = asyncio.run_coroutine_threadsafe(self._async_read_once(), self._loop)
        return True

    def _run_async_loop(self, target: str) -> None:
        """Dedicated asyncio event loop running inside the daemon thread"""
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._stop_event = asyncio.Event()
        try:
            self._loop.run_until_complete(self._ble_main(target))
        finally:
            self._loop.close()

    async def _ble_main(self, target: str) -> None:
        """Finds the STM32WB55, connects, and subscribes to notifications"""
        try:
            self._notify_status(False, f"Scanning for '{target}'...")

            device = await BleakScanner.find_device_by_name(
                target, timeout=self._ble_config.scan_timeout_s
            )
            if device is None:
                device = await BleakScanner.find_device_by_address(
                    target, timeout=self._ble_config.scan_timeout_s
                )

            if device is None:
                self._notify_status(False, f"Device '{target}' not found via BLE.")
                self._running = False
                return

            def _on_disconnect(_client: BleakClient) -> None:
                if self._running:
                    self._notify_status(False, "BLE device disconnected.")
                if self._stop_event and not self._stop_event.is_set():
                    self._stop_event.set()

            async with BleakClient(
                device, disconnected_callback=_on_disconnect
            ) as client:
                self._client = client


                await client.start_notify(
                    self._ble_config.force_char_uuid,
                    self._notification_handler,
                )

                self._notify_status(
                    True, f"Connected to {device.name} ({device.address})"
                )

                if self._stop_event:
                    _ = await self._stop_event.wait()

                if client.is_connected:
                    await client.stop_notify(self._ble_config.force_char_uuid)

        except (BleakError, TimeoutError, OSError) as exc:
            self._notify_status(False, f"BLE Error: {exc}")

    async def _async_read_once(self) -> None:
        """Perform a GATT read and process the returned samples."""

        if self._client and self._client.is_connected:
            try:
                raw_bytes = await self._client.read_gatt_char(
                    self._ble_config.force_char_uuid
                )

                for telemetry in self._parse_payload(bytes(raw_bytes)):
                    self._push_to_queue(telemetry)

            except (BleakError, TimeoutError, OSError) as exc:
                logger.warning(
                    "Failed to read GATT characteristic: %s", exc
                )
                
    def _notification_handler(
        self,
        _characteristic: BleakGATTCharacteristic,
        data: bytearray,
    ) -> None:
        """Process all samples received in a BLE notification."""

        for telemetry in self._parse_payload(bytes(data)):
            self._push_to_queue(telemetry)

    def _parse_payload(self, payload: bytes) -> list[HandTelemetry]:
        """Decode a BLE packet containing 30 four-channel samples."""

        if len(payload) != self._ble_config.payload_size_bytes:
            logger.warning(
                "Invalid BLE payload size: expected %d, received %d",
                self._ble_config.payload_size_bytes,
                len(payload),
            )
            return []

        try:
            values = struct.unpack(
                self._ble_config.struct_format,
                payload,
            )
        except struct.error:
            logger.exception("Failed to decode BLE payload")
            return []

        num_sensors = self._hw_config.num_sensors
        threshold = self._hw_config.led_threshold_default

        samples: list[HandTelemetry] = []

        for i in range(0, len(values), num_sensors):
            sensors = list(values[i:i + num_sensors])

            leds = [
                val >= threshold
                for val in sensors[:self._hw_config.num_leds]
            ]

            samples.append(
                HandTelemetry(
                    sensors=sensors,
                    leds=leds,
                    raw_line=f"[BLE] {sensors}",
                )
            )

        return samples

    def _push_to_queue(self, item: HandTelemetry) -> None:
        """Forward telemetry to the logger and UI queue."""

        if self._on_sample is not None:
            self._on_sample(item)

        if self.data_queue.full():
            try:
                self.data_queue.get_nowait()
            except queue.Empty:
                pass

        self.data_queue.put_nowait(item)

    def _notify_status(self, connected: bool, message: str) -> None:
        if self._on_status_change:
            self._on_status_change(connected, message)
