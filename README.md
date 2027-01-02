# PX Hand Measurements

PX Hand Measurements is a prototype for acquiring hand sensor data. The repository currently contains STM32 firmware, a Python desktop application, and KiCad board-design files.

> **Current status:** the BLE batches sent by the firmware have the size and layout that the desktop application decodes. The USB CDC output is binary, which the application's serial parser does not decode, so the USB path does not work end to end.

## Overview

The diagram below shows the measurement flow.

```text
Sensors / analog circuit
          |
          v
STM32WB55 firmware (ADC: C0-C3; PWM outputs)
          |
          |-- BLE, 240-byte batches ------> BleWorker ------------------+
          |                                                             |
          '-- USB CDC, 128-byte batches     SerialWorker / simulation --+
              (binary: not decoded by                                   |
               SerialWorker)                                            |
                                   +------------------------------------+
                                   |                   |
                                   v                   v
                              DataLogger           Tkinter UI
                                   |
                                   | .xlsx
                                   v
                              DataMerger ---> consolidated .csv

hardware/kicad_project: schematic and PCB for the electronics
hardware/freecad: mechanical prototype macro
```

## Repository structure

| Path | Contents |
| --- | --- |
| `firmware/Firmware_Projet_HAND/` | STM32CubeIDE/CubeMX project for the STM32WB55 |
| `firmware/Firmware_Projet_HAND/Core/Src/main.c` | ADC acquisition, USB CDC and BLE batching, and PWM updates |
| `firmware/Firmware_Projet_HAND/STM32_WPAN/App/` | BLE application code |
| `firmware/Firmware_Projet_HAND/Firmware_Projet_HAND.ioc` | STM32CubeMX peripheral and pin configuration |
| `host_app/README.md` | Desktop application setup and usage |
| `host_app/docs/architecture.md` | Desktop application architecture |
| `host_app/docs/data-formats.md` | Desktop application data formats |
| `host_app/src/main.py` | Python desktop application entry point using Tkinter |
| `host_app/src/config.py` | Serial, hardware, and UI configuration dataclasses |
| `host_app/src/models/telemetry.py` | Telemetry data model |
| `host_app/src/services/serial_worker.py` | Serial-port reading, parsing, and simulated telemetry |
| `host_app/src/services/data_logger.py` | Excel capture service |
| `host_app/src/services/data_merger.py` | Excel-to-CSV consolidation service |
| `host_app/requirements.txt` | Python dependency file |
| `hardware/kicad_project/` | KiCad schematic, PCB layout, and project |
| `hardware/freecad/px_hand_fixture.FCMacro` | FreeCAD macro for a provisional mechanical fixture model |
| `hardware/freecad/px_hand_fixture_v2.FCMacro` | FreeCAD macro for three independent vertical sensor supports |
| `hardware/kicad_project/pcb projet-backups/` | KiCad board backups |

## STM32 firmware

The firmware project is in `firmware/Firmware_Projet_HAND/` and targets the **STM32WB55RGVx**. TIM16 triggers ADC1 with DMA to sample four channels at a nominal 5 kHz:

| Firmware label | ADC input | ADC pin | PWM output | PWM pin |
| --- | --- | --- | --- | --- |
| `C0` | `ADC1_IN1` | `PC0` | `TIM1_CH1` | `PA8` |
| `C1` | `ADC1_IN2` | `PC1` | `TIM1_CH2N` | `PB8` |
| `C2` | `ADC1_IN3` | `PC2` | `TIM2_CH1` | `PA15` |
| `C3` | `ADC1_IN5` | `PA0` | `TIM2_CH4` | `PA3` |

Samples are sent in binary, as little-endian `uint16` values in the order `C0, C1, C2, C3`:

| Link | Samples per batch | Batch size |
| --- | --- | --- |
| BLE (`Force_Data` notifications, while subscribed) | 30 | 240 bytes |
| USB CDC | 16 | 128 bytes |

The firmware also updates four PWM outputs from the ADC readings about every 50 ms. An output stays off for readings up to 2000.

### Build and flash

1. Install **STM32CubeIDE** and the matching STM32WB firmware package.
2. Open `firmware/Firmware_Projet_HAND/` as an existing STM32CubeIDE project.
3. Check the target and build settings, then build in the IDE.
4. Connect the board and flash it using the procedure for your board and programmer.

## Python desktop application

`host_app/` contains a Tkinter desktop application, currently an MVP, that receives the four sensor channels (C0–C3), displays them live, records trials to an Excel workbook and summarizes the workbook into a CSV file. Setup and usage instructions are in [the host application README](host_app/README.md). See also its [architecture](host_app/docs/architecture.md) and [data formats](host_app/docs/data-formats.md) documents.

### Features

| Area | What it does |
| --- | --- |
| UART | Reads one sample per line at a configurable baud rate (default `115200`), as JSON (`s`/`sensors`, optional `l`/`leds`) or as numbers separated by spaces, commas or semicolons. It can also send text commands to the board. |
| Bluetooth LE | Scans for and connects to the board (default name `HAND_SENSOR`), then receives notifications from characteristic `00000000-8e22-4541-9d4c-21edae82ed19`. |
| Simulation | Generates four phase-shifted sine waves, so the application can run without hardware. |
| Live view | Shows current values, threshold indicators (`>= 2048` unless the UART data provides LED states) and a rolling plot per channel (10-second window, limited to the latest 2,000 points). |
| Trial capture | Records with play, pause, resume and stop, tagging samples with subject and trial metadata. Each workbook holds a single subject. A failed save keeps the samples for retry. |
| Consolidation | Computes average, minimum and maximum per channel from the active workbook. |

Each BLE packet is 240 bytes: 30 frames of `C0, C1, C2, C3`, encoded as little-endian `uint16`.

### Recorded data

The workbook has one row per sample:

```text
Timestamp, Name, DOB, Age, Description, Movement, Finger, Sensor Position, C0, C1, C2, C3
```

`Push` and `Pull` record only `C3`; all other movements record `C0`, `C1` and `C2`. Unused channels are written as `-`.

The summary is a semicolon-separated CSV grouped by movement, finger and sensor position. `C0`, `C1` and `C2` are reported as phalanges 1, 2 and 3; `C3` is reported with phalange `-`.

### Architecture

| Module (under `host_app/src/`) | Responsibility |
| --- | --- |
| `main.py` | Entry point |
| `config.py` | Serial, BLE, hardware, logging and UI settings |
| `models/telemetry.py` | Sample and trial metadata models |
| `services/serial_worker.py` | UART reading, parsing and simulation |
| `services/ble_worker.py` | BLE connection and packet decoding |
| `services/data_logger.py` | Capture state machine and `.xlsx` persistence |
| `services/data_merger.py` | Workbook-to-CSV consolidation |
| `ui/app_window.py` | Main window |
| `ui/live_sensor_plot.py` | Rolling time-series plot |

```text
SerialWorker / BleWorker --+--> DataLoggerService (every sample, while recording)
                           +--> bounded queue --> Tkinter UI (polled every 30 ms)
```

Data acquisition and workbook saving run in background threads. The logger receives samples before the UI queue, so samples dropped by a slow interface are still recorded.

Automated tests in `host_app/tests/` cover the capture cycle, retry after a failed save, CSV consolidation and the plot's time window. The scripts in `host_app/tests/BLE/` are manual checks that require hardware.

### Current limitations

- The serial parser reads text lines and does not decode the binary batches that the firmware sends over USB.
- At 5 kHz, the live plot's 2,000 points cannot fill its 10-second window, and one Excel worksheet holds only about 3.5 minutes of samples.
- Batches carry no sequence number, so the application cannot detect lost data.
- `Timestamp` is when the computer processed the sample, not when the board acquired it. The 30 frames of a BLE packet get nearly identical timestamps.
- Samples are held in memory until the capture is stopped, so an application crash loses the capture in progress.

## KiCad board design

The KiCad project files are in `hardware/kicad_project/`:

- `pcb projet.kicad_pro` - project settings
- `pcb projet.kicad_sch` - schematic
- `pcb projet.kicad_pcb` - PCB layout

Open the `.kicad_pro` file in KiCad to inspect the schematic and board together. Check the component pin assignments, power, connectors, and consistency with the firmware before manufacturing or changing the hardware.

## FreeCAD mechanical prototype

`hardware/freecad/px_hand_fixture.FCMacro` generates a concept model in FreeCAD. Opening the `.FCMacro` with **File > Open** shows its code in the macro editor; it does not run it. With the macro open in the editor, use the **Execute macro** button (play icon) to run it. The macro creates a new document; use **Save As** to save the resulting model as `.FCStd`. Alternatively, install the macro in FreeCAD's configured macro directory and run it from **Macro > Macros**.

The current provisional model includes:

- A base approximately `101.25 x 122.53 x 8 mm`, with a 12 x 8 staggered triangular pattern of through-holes.
- Hole diameter `2.5 mm`, clear gap between hole edges `8 mm`, and `10 mm` margin from the outer holes to the base edge.
- One side wall approximately `90 x 20 x 4 mm`, aligned with an interior row of the base so all four modeled fingers are supported.
- Three separate sensor-carriage groups that can be repositioned along the finger-length axis. Each has an `8 x 8 x 4 mm` sensor placeholder (reduced 20% from the previous placeholder), illustrative rollers, and a lock-knob placeholder.
- Four isolated finger references (no palm or thumb), with the index finger against the sensors and the middle finger on the opposite side of the wall. Each finger has cylindrical phalanges and smaller colored markers at its DIP, PIP, and MCP joints.

The 90 mm wall and rails provide travel for the longest modeled finger (82 mm); the three carriages start at 20%, 50%, and 80% of the rail, near the three phalange regions. Sensor dimensions are still placeholders because the physical sensor has not been selected. Joint locations and finger lengths are schematic proportions for visualization. The orange spheres mark the distal interphalangeal (DIP), proximal interphalangeal (PIP), and metacarpophalangeal (MCP) joints; they do not represent fingernails. The model is not a fit or anatomical validation.

The macro's dimensions are constants near the top of the file. The generated solids are a visual prototype, not a fully constrained mechanism: carriage travel, roller clearances, locking force, wall attachment, and print tolerances still require design review and physical testing. Edit the macro parameters and rerun it to generate a revised document.

### V2: vertical sensor supports

`hardware/freecad/px_hand_fixture_v2.FCMacro` is a separate concept that keeps the same perforated base and finger references but replaces the horizontal wall with three independent vertical boards. Each board is 12 x 4 x 40 mm above the base, has one 2.2 mm locating peg for a base hole, and carries one 8 x 8 x 4 mm sensor placeholder on illustrative vertical rails.

Use **Edit > Transform** on a `Vertical support` group to reposition the whole support, including its sensor, at another hole. Use Transform on its nested `Sensor carriage` group to adjust the sensor vertically. These movements are manual and unconstrained: align the peg with a hole, keep the carriage on the rails, and check for collisions with the base, other supports, and fingers. The 10 mm tall carriage fits within the 40 mm rails when its center is 5–35 mm above the base. The model does not demonstrate a functional sliding or locking mechanism, stability with a single peg, or compatibility with every finger size or movement; those details and the actual sensor dimensions require design and physical validation.
