# Architecture

## Layers

| Layer | Modules | Responsibility |
|---|---|---|
| User interface | `ui/app_window.py`, `ui/live_sensor_plot.py` | Widgets, plots, user actions |
| Services | `services/*` | Communication, recording, merging |
| Models | `models/telemetry.py` | Data structures |
| Configuration | `config.py` | Parameters |

## Class diagram

```mermaid
classDiagram
    class PxHandAppWindow {
        -Queue data_queue
        -schedule_queue_poll()
    }
    class BleWorker {
        +connect(address_or_name)
        +disconnect()
        +read_once() bool
    }
    class SerialWorker {
        +connect(port, baudrate)
        +start_simulation()
        +disconnect()
        +send_command(cmd) bool
    }
    class DataLoggerService {
        +create_session_workbook() Path
        +start_capture(metadata)
        +pause_capture()
        +resume_capture()
        +record_sample(sample)
        +stop_capture(on_complete)
    }
    class DataMergerService {
        +merge_workbook(file_path) Path
    }
    class LiveSensorPlot {
        +add_sample(sample)
        +redraw(now)
    }
    class HandTelemetry {
        +list sensors
        +list leds
        +float timestamp
        +str raw_line
    }
    class TrialMetadata {
        +str name
        +str dob
        +str age
        +str description
        +str movement
        +str finger
        +str sensor_position
    }
    class CaptureState {
        <<enumeration>>
        IDLE
        RECORDING
        PAUSED
        SAVING
    }

    PxHandAppWindow *-- BleWorker
    PxHandAppWindow *-- SerialWorker
    PxHandAppWindow *-- DataLoggerService
    PxHandAppWindow *-- DataMergerService
    PxHandAppWindow *-- "4" LiveSensorPlot
    BleWorker ..> DataLoggerService : on_sample
    SerialWorker ..> DataLoggerService : on_sample
    BleWorker ..> HandTelemetry : creates
    SerialWorker ..> HandTelemetry : creates
    DataLoggerService ..> HandTelemetry : records
    DataLoggerService ..> TrialMetadata : uses
    DataLoggerService --> CaptureState
    LiveSensorPlot ..> HandTelemetry : consumes
```

## Data flow (BLE)

```mermaid
sequenceDiagram
    participant D as STM32WB55
    participant B as BleWorker (BLE thread)
    participant L as DataLoggerService
    participant Q as Queue (max 64)
    participant U as UI (Tk thread)

    D->>B: 240-byte notification
    loop 30 samples per packet
        B->>L: record_sample(sample)
        B->>Q: put_nowait(sample)
    end
    loop every 30 ms
        U->>Q: get_nowait() until empty
        U->>U: update values and LEDs
    end
    loop at most once every 100 ms
        U->>U: redraw plots
    end
```

## Capture states

```mermaid
stateDiagram-v2
    [*] --> IDLE
    IDLE --> RECORDING : start_capture
    RECORDING --> PAUSED : pause_capture
    PAUSED --> RECORDING : resume_capture
    RECORDING --> SAVING : stop_capture
    PAUSED --> SAVING : stop_capture
    SAVING --> IDLE : success
    SAVING --> PAUSED : failure
```

## Concurrency

- Only the Tkinter thread should modify widgets. It polls the queue periodically.
- BLE runs in its own thread with an `asyncio` event loop. UART and simulation use another thread.
- BLE scanning runs in a separate thread. Scan results and BLE status messages are handed to the UI with `root.after`.
- `DataLoggerService` protects its state with a `Lock`.
- The `.xlsx` file is saved in a separate thread, and the result returns to the UI through a queue.

## Design decisions

- **Recording independent of the display:** the logger receives samples through a callback. When the queue is full, the oldest sample is dropped from the display only.
- **Safe writes:** captured samples are saved to a temporary file that then replaces the original workbook.
- **Save failure:** samples stay in memory and the user can press **Stop** again.

## Known limitation

`SerialWorker` does not call `on_sample` yet, so UART and simulation samples are not recorded.
