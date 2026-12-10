"""MVP Tkinter UI for validating PX-HAND backend services."""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

from src.config import AppConfig
from src.models.telemetry import HandTelemetry, TrialMetadata
from src.services.ble_worker import BleWorker
from src.services.data_logger import CaptureState, DataLoggerService
from src.services.data_merger import DataMergerService
from src.services.serial_worker import SerialWorker
from src.ui.live_sensor_plot import LiveSensorPlot


class PxHandAppWindow:
    """Main window to validate Serial, Simulation, BLE, Logger, and Merger."""

    def __init__(self, root: tk.Tk, config: AppConfig | None = None) -> None:
        self._root: tk.Tk = root
        self._config: AppConfig = config or AppConfig()

        self._root.title(self._config.ui.title)
        self._root.geometry(self._config.ui.geometry)
        self._root.protocol("WM_DELETE_WINDOW", self._on_close)

        # Shared telemetry state
        self._data_queue: queue.Queue[HandTelemetry] = queue.Queue(maxsize=64)
        self._latest_telemetry: HandTelemetry = HandTelemetry()

        # Backend services
        self._logger_service = DataLoggerService(config=self._config.logging)
        self._save_results: queue.Queue[tuple[bool, str]] = queue.Queue()
        self._save_pending = False
        self._plots: list[LiveSensorPlot] = []
        self._last_graph_refresh = 0.0
        self._serial_worker: SerialWorker = SerialWorker(
            data_queue=self._data_queue,
            serial_config=self._config.serial,
            hw_config=self._config.hardware,
            on_sample=self._logger_service.record_sample,
        )
        self._ble_worker: BleWorker = BleWorker(
            data_queue=self._data_queue,
            ble_config=self._config.ble,
            hw_config=self._config.hardware,
            on_sample=self._logger_service.record_sample,
            on_status_change=self._on_ble_status_threadsafe,
        )
        self._merger_service: DataMergerService = DataMergerService(
            config=self._config.logging
        )

        # UI Variables
        self._port_var: tk.StringVar = tk.StringVar()
        self._baud_var: tk.StringVar = tk.StringVar(
            value=str(self._config.serial.default_baudrate)
        )
        self._cmd_var: tk.StringVar = tk.StringVar()
        self._ble_target_var: tk.StringVar = tk.StringVar(
            value=self._config.ble.device_name
        )
        self._status_var: tk.StringVar = tk.StringVar(value="Idle")
        self._raw_line_var: tk.StringVar = tk.StringVar(value="No data received yet.")

        self._sensor_vars: list[tk.StringVar] = [
            tk.StringVar(value="0") for _ in range(self._config.hardware.num_sensors)
        ]
        self._led_labels: list[tk.Label] = []

        # Metadata / Logger Variables
        self._name_var: tk.StringVar = tk.StringVar(value="Test Subject")
        self._dob_var: tk.StringVar = tk.StringVar(value="2000-01-01")
        self._age_var: tk.StringVar = tk.StringVar(value="26")
        self._desc_var: tk.StringVar = tk.StringVar(value="MVP Validation")
        self._movement_var: tk.StringVar = tk.StringVar(
            value=self._config.logging.movements[0]
        )
        self._finger_var: tk.StringVar = tk.StringVar(
            value=self._config.logging.fingers[0]
        )
        self._sensor_position_var: tk.StringVar = tk.StringVar(
            value=self._config.logging.sensor_positions[0]
        )
        self._file_var: tk.StringVar = tk.StringVar(value="No workbook created")
        self._capture_progress_var: tk.StringVar = tk.StringVar(value="Ready")

        self._build_ui()
        self._sync_capture_controls()
        self._refresh_serial_ports()
        self._schedule_queue_poll()

    def _build_ui(self) -> None:
        # --- STATUS BAR ---
        status_bar = ttk.Label(
            self._root,
            textvariable=self._status_var,
            relief=tk.SUNKEN,
            anchor=tk.W,
            padding=(6, 3),
        )
        status_bar.pack(side=tk.BOTTOM, fill=tk.X)

        main_frame = ttk.Frame(self._root, padding=10)
        main_frame.pack(fill=tk.BOTH, expand=True)

        # --- 1. SERIAL & SIMULATION ---
        serial_frame = ttk.LabelFrame(
            main_frame, text="1. UART Serial / Simulation", padding=8
        )
        serial_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(serial_frame, text="Port:").grid(row=0, column=0, padx=4, pady=4)
        self._port_combo = ttk.Combobox(
            serial_frame, textvariable=self._port_var, width=18, state="readonly"
        )
        self._port_combo.grid(row=0, column=1, padx=4, pady=4)

        ttk.Button(
            serial_frame, text="Refresh", command=self._refresh_serial_ports
        ).grid(row=0, column=2, padx=4, pady=4)

        ttk.Label(serial_frame, text="Baud:").grid(row=0, column=3, padx=4, pady=4)
        baud_combo = ttk.Combobox(
            serial_frame,
            textvariable=self._baud_var,
            values=[str(b) for b in self._config.serial.baudrate_options],
            width=10,
            state="readonly",
        )
        baud_combo.grid(row=0, column=4, padx=4, pady=4)

        ttk.Button(
            serial_frame, text="Connect Serial", command=self._connect_serial
        ).grid(row=0, column=5, padx=4, pady=4)
        ttk.Button(serial_frame, text="Start Sim", command=self._start_simulation).grid(
            row=0, column=6, padx=4, pady=4
        )
        ttk.Button(
            serial_frame, text="Disconnect", command=self._disconnect_serial
        ).grid(row=0, column=7, padx=4, pady=4)

        ttk.Label(serial_frame, text="UART Cmd:").grid(row=1, column=0, padx=4, pady=4)
        ttk.Entry(serial_frame, textvariable=self._cmd_var, width=30).grid(
            row=1, column=1, columnspan=3, sticky=tk.EW, padx=4, pady=4
        )
        ttk.Button(serial_frame, text="Send Cmd", command=self._send_serial_cmd).grid(
            row=1, column=4, padx=4, pady=4
        )

        # --- 2. BLE CONNECTION ---
        ble_frame = ttk.LabelFrame(main_frame, text="2. BLE (STM32WB55)", padding=8)
        ble_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(ble_frame, text="Name / Addr:").grid(row=0, column=0, padx=4, pady=4)
        self._ble_combo = ttk.Combobox(
            ble_frame, textvariable=self._ble_target_var, width=28
        )
        self._ble_combo.grid(row=0, column=1, padx=4, pady=4)

        ttk.Button(ble_frame, text="Scan BLE", command=self._scan_ble).grid(
            row=0, column=2, padx=4, pady=4
        )
        ttk.Button(ble_frame, text="Connect BLE", command=self._connect_ble).grid(
            row=0, column=3, padx=4, pady=4
        )
        ttk.Button(ble_frame, text="Read Once", command=self._ble_read_once).grid(
            row=0, column=4, padx=4, pady=4
        )
        ttk.Button(ble_frame, text="Disconnect BLE", command=self._disconnect_ble).grid(
            row=0, column=5, padx=4, pady=4
        )

        # --- 3. LIVE TELEMETRY ---
        telem_frame = ttk.LabelFrame(
            main_frame, text="3. Live Telemetry (Sensors & LEDs)", padding=8
        )
        telem_frame.pack(fill=tk.X, pady=(0, 8))

        for idx in range(self._config.hardware.num_sensors):
            col_frame = ttk.Frame(telem_frame, padding=6)
            col_frame.grid(row=0, column=idx, padx=12)

            ttk.Label(
                col_frame, text=f"Sensor C{idx}", font=("TkDefaultFont", 10, "bold")
            ).pack()
            ttk.Label(
                col_frame,
                textvariable=self._sensor_vars[idx],
                font=("TkDefaultFont", 16),
            ).pack(pady=4)

            led_lbl = tk.Label(
                col_frame,
                text=f"LED {idx}: OFF",
                bg="#555555",
                fg="white",
                width=10,
                relief=tk.RIDGE,
            )
            led_lbl.pack()
            self._led_labels.append(led_lbl)

        ttk.Label(
            telem_frame,
            textvariable=self._raw_line_var,
            foreground="#333333",
        ).grid(row=1, column=0, columnspan=4, sticky=tk.W, pady=(8, 0))

        # --- 4. DATA LOGGER & MERGER ---
        log_frame = ttk.LabelFrame(
            main_frame, text="4. Trial Data Logger & Merger", padding=8
        )
        log_frame.pack(fill=tk.X, pady=(0, 8))

        ttk.Label(log_frame, text="Name:").grid(row=0, column=0, sticky=tk.W, padx=4)
        ttk.Entry(log_frame, textvariable=self._name_var, width=16).grid(
            row=0, column=1, padx=4, pady=2
        )

        ttk.Label(log_frame, text="DOB:").grid(row=0, column=2, sticky=tk.W, padx=4)
        ttk.Entry(log_frame, textvariable=self._dob_var, width=12).grid(
            row=0, column=3, padx=4, pady=2
        )

        ttk.Label(log_frame, text="Age:").grid(row=0, column=4, sticky=tk.W, padx=4)
        ttk.Entry(log_frame, textvariable=self._age_var, width=6).grid(
            row=0, column=5, padx=4, pady=2
        )

        ttk.Label(log_frame, text="Desc:").grid(row=1, column=0, sticky=tk.W, padx=4)
        ttk.Entry(log_frame, textvariable=self._desc_var, width=16).grid(
            row=1, column=1, padx=4, pady=2
        )

        ttk.Label(log_frame, text="Movement:").grid(
            row=1, column=2, sticky=tk.W, padx=4
        )
        ttk.Combobox(
            log_frame,
            textvariable=self._movement_var,
            values=list(self._config.logging.movements),
            width=15,
            state="readonly",
        ).grid(row=1, column=3, padx=4, pady=2)

        ttk.Label(log_frame, text="Finger:").grid(row=1, column=4, sticky=tk.W, padx=4)
        ttk.Combobox(
            log_frame,
            textvariable=self._finger_var,
            values=list(self._config.logging.fingers),
            width=10,
            state="readonly",
        ).grid(row=1, column=5, padx=4, pady=2)

        ttk.Label(log_frame, text="Sensor position:").grid(
            row=1, column=6, sticky=tk.W, padx=4
        )
        ttk.Combobox(
            log_frame,
            textvariable=self._sensor_position_var,
            values=list(self._config.logging.sensor_positions),
            width=15,
            state="readonly",
        ).grid(row=1, column=7, padx=4, pady=2)

        self._metadata_widgets = [
            widget for widget in log_frame.winfo_children()
            if isinstance(widget, (ttk.Entry, ttk.Combobox))
        ]

        btn_row = ttk.Frame(log_frame)
        btn_row.grid(row=2, column=0, columnspan=8, sticky=tk.W, pady=(8, 4))
        self._new_button = ttk.Button(
            btn_row, text="1. New Workbook (.xlsx)", command=self._create_workbook
        )
        self._new_button.pack(side=tk.LEFT, padx=4)
        self._play_pause_button = ttk.Button(
            btn_row, text="2. Play", command=self._toggle_capture
        )
        self._play_pause_button.pack(side=tk.LEFT, padx=4)
        self._stop_button = ttk.Button(
            btn_row, text="Stop", command=self._stop_capture
        )
        self._stop_button.pack(side=tk.LEFT, padx=4)
        self._merge_button = ttk.Button(
            btn_row, text="3. Merge Workbook (.csv)", command=self._merge_current_workbook
        )
        self._merge_button.pack(side=tk.LEFT, padx=4)

        ttk.Label(log_frame, textvariable=self._file_var).grid(
            row=3, column=0, columnspan=8, sticky=tk.W, padx=4
        )
        ttk.Label(log_frame, textvariable=self._capture_progress_var).grid(
            row=4, column=0, columnspan=8, sticky=tk.W, padx=4
        )

        # --- 5. LIVE SENSOR GRAPHS ---
        graph_frame = ttk.LabelFrame(main_frame, text="5. Live Sensor Graphs (raw values)", padding=6)
        graph_frame.pack(fill=tk.BOTH, expand=True)
        for idx in range(self._config.hardware.num_sensors):
            panel = ttk.LabelFrame(graph_frame, text=f"Sensor C{idx}", padding=3)
            row, col = divmod(idx, 2)
            panel.grid(row=row, column=col, sticky=tk.NSEW, padx=3, pady=3)
            graph_frame.columnconfigure(col, weight=1)
            graph_frame.rowconfigure(row, weight=1)
            plot = LiveSensorPlot(
                panel, idx, self._config.ui.graph_window_s,
                self._config.ui.graph_max_points, self._config.hardware.adc_max_value,
            )
            plot.canvas.pack(fill=tk.BOTH, expand=True)
            self._plots.append(plot)

    # --- SERIAL ACTIONS ---
    def _refresh_serial_ports(self) -> None:
        ports = SerialWorker.list_available_ports()
        self._port_combo["values"] = ports
        if ports:
            self._port_var.set(ports[0])
        else:
            self._port_var.set("")

    def _connect_serial(self) -> None:
        port = self._port_var.get()
        if not port:
            _ = messagebox.showwarning("Serial", "No serial port selected.")
            return
        try:
            baud = int(self._baud_var.get())
            self._ble_worker.disconnect()
            self._serial_worker.connect(port=port, baudrate=baud)
            self._status_var.set(f"Connected to Serial {port} @ {baud}")
        except Exception as exc:
            _ = messagebox.showerror("Serial Error", str(exc))

    def _start_simulation(self) -> None:
        self._ble_worker.disconnect()
        self._serial_worker.start_simulation()
        self._status_var.set("Running UART Simulation Mode...")

    def _disconnect_serial(self) -> None:
        self._serial_worker.disconnect()
        self._status_var.set("Serial / Simulation disconnected.")

    def _send_serial_cmd(self) -> None:
        cmd = self._cmd_var.get()
        if not cmd:
            return
        ok = self._serial_worker.send_command(cmd)
        if ok:
            self._status_var.set(f"Sent UART cmd: {cmd}")
            self._cmd_var.set("")
        else:
            self._status_var.set("Failed to send cmd (Serial not open).")

    # --- BLE ACTIONS ---
    def _scan_ble(self) -> None:
        self._status_var.set("Scanning BLE devices...")

        def _worker() -> None:
            try:
                devices = BleWorker.scan_devices(
                    timeout=self._config.ble.scan_timeout_s
                )
                formatted = [f"{name} | {addr}" for name, addr in devices]
                self._root.after(0, lambda: self._on_ble_scan_done(formatted))
            except Exception as exc:
                self._root.after(
                    0, lambda: self._status_var.set(f"BLE Scan error: {exc}")
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _on_ble_scan_done(self, items: list[str]) -> None:
        self._ble_combo["values"] = items
        if items:
            self._ble_target_var.set(items[0])
            self._status_var.set(f"Found {len(items)} BLE device(s).")
        else:
            self._status_var.set("No BLE devices found.")

    def _connect_ble(self) -> None:
        raw_target = self._ble_target_var.get().strip()
        if not raw_target:
            return
        # Extract address if user selected "Name | Address" from scan results
        target = raw_target.split("|")[-1].strip() if "|" in raw_target else raw_target
        self._serial_worker.disconnect()
        self._ble_worker.connect(address_or_name=target)

    def _ble_read_once(self) -> None:
        if not self._ble_worker.read_once():
            self._status_var.set("BLE not connected for GATT READ.")

    def _disconnect_ble(self) -> None:
        self._ble_worker.disconnect()

    def _on_ble_status_threadsafe(self, _connected: bool, message: str) -> None:
        self._root.after(0, lambda: self._status_var.set(message))

    # --- LOGGER & MERGER ACTIONS ---
    def _sync_capture_controls(self) -> None:
        state = self._logger_service.state
        busy = self._save_pending or state != CaptureState.IDLE
        saving = self._save_pending or state == CaptureState.SAVING
        self._new_button.configure(state="disabled" if busy else "normal")
        label = {
            CaptureState.IDLE: "2. Play",
            CaptureState.RECORDING: "2. Pause",
            CaptureState.PAUSED: "2. Resume",
            CaptureState.SAVING: "Saving...",
        }[state]
        self._play_pause_button.configure(
            text="Saving..." if saving else label,
            state="disabled" if saving or self._logger_service.current_file is None else "normal",
        )
        self._stop_button.configure(
            state="normal" if busy and not saving else "disabled"
        )
        self._merge_button.configure(
            state="normal" if not busy and self._logger_service.has_saved_samples else "disabled"
        )
        for widget in self._metadata_widgets:
            widget.configure(
                state="disabled" if busy else (
                    "readonly" if isinstance(widget, ttk.Combobox) else "normal"
                )
            )

    def _create_workbook(self) -> None:
        try:
            path = self._logger_service.create_session_workbook()
            self._file_var.set(f"Active File: {path}")
            self._status_var.set(f"Created workbook: {path.name}")
            self._capture_progress_var.set("Ready")
            self._sync_capture_controls()
        except Exception as exc:
            messagebox.showwarning("Workbook", str(exc))

    def _toggle_capture(self) -> None:
        state = self._logger_service.state
        try:
            if self._save_pending or state == CaptureState.SAVING:
                return
            if state == CaptureState.RECORDING:
                self._logger_service.pause_capture()
            elif state == CaptureState.PAUSED:
                self._logger_service.resume_capture()
            else:
                meta = TrialMetadata(
                    name=self._name_var.get().strip(),
                    dob=self._dob_var.get().strip(),
                    age=self._age_var.get().strip(),
                    description=self._desc_var.get(),
                    movement=self._movement_var.get(),
                    finger=self._finger_var.get(),
                    sensor_position=self._sensor_position_var.get(),
                )
                self._logger_service.start_capture(meta)
            state = self._logger_service.state
            self._status_var.set("Capture paused" if state == CaptureState.PAUSED else "Recording")
            self._sync_capture_controls()
        except Exception as exc:
            messagebox.showwarning("Capture", str(exc))

    def _stop_capture(self) -> None:
        if self._save_pending:
            return
        try:
            self._save_pending = True
            self._logger_service.stop_capture(
                on_complete=lambda ok, msg: self._save_results.put((ok, msg))
            )
            self._capture_progress_var.set("Saving workbook...")
            self._sync_capture_controls()
        except Exception as exc:
            self._save_pending = False
            self._sync_capture_controls()
            messagebox.showwarning("Capture", str(exc))

    def _on_capture_complete(self, ok: bool, message: str) -> None:
        self._save_pending = False
        self._capture_progress_var.set(message)
        self._status_var.set(message)
        self._sync_capture_controls()
        if not ok:
            messagebox.showwarning("Capture", message)

    def _merge_current_workbook(self) -> None:
        if self._save_pending or self._logger_service.is_capturing:
            messagebox.showwarning("Merger", "Stop the capture and wait for saving.")
            return
        path = self._logger_service.current_file
        if path is None or not self._logger_service.has_saved_samples:
            messagebox.showwarning("Merger", "No saved samples in the active workbook.")
            return
        try:
            output = self._merger_service.merge_workbook(path)
            msg = f"Merged CSV generated: {output.name}"
            self._status_var.set(msg)
            messagebox.showinfo("Merger", msg)
        except Exception as exc:
            msg = f"Merge failed: {exc}"
            self._status_var.set(msg)
            messagebox.showwarning("Merger", msg)

    # --- QUEUE POLLING & CLEANUP ---
    def _schedule_queue_poll(self) -> None:
        latest: HandTelemetry | None = None
        for _ in range(256):
            try:
                latest = self._data_queue.get_nowait()
                for plot in self._plots:
                    plot.add_sample(latest)
            except queue.Empty:
                break

        if latest is not None:
            self._latest_telemetry = latest
            for idx, val in enumerate(latest.sensors[: len(self._sensor_vars)]):
                self._sensor_vars[idx].set(str(val))
            for idx, state in enumerate(latest.leds[: len(self._led_labels)]):
                if state:
                    self._led_labels[idx].configure(text=f"LED {idx}: ON", bg="#2e7d32")
                else:
                    self._led_labels[idx].configure(
                        text=f"LED {idx}: OFF", bg="#555555"
                    )
            self._raw_line_var.set(latest.raw_line)

        now = time.monotonic()
        if now - self._last_graph_refresh >= self._config.ui.graph_refresh_ms / 1000:
            wall_now = time.time()
            for plot in self._plots:
                plot.redraw(wall_now)
            self._last_graph_refresh = now

        if not self._save_pending:
            state = self._logger_service.state
            if state in (CaptureState.RECORDING, CaptureState.PAUSED):
                self._capture_progress_var.set(
                    f"{state.value.capitalize()}: {self._logger_service.sample_count} samples"
                )
        try:
            ok, msg = self._save_results.get_nowait()
        except queue.Empty:
            pass
        else:
            self._on_capture_complete(ok, msg)

        self._root.after(self._config.ui.refresh_rate_ms, self._schedule_queue_poll)

    def _on_close(self) -> None:
        if self._save_pending or self._logger_service.is_capturing:
            messagebox.showwarning("Capture", "Stop and save the capture before closing.")
            return
        self._serial_worker.disconnect()
        self._ble_worker.disconnect()
        self._root.destroy()
