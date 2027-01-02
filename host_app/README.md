# Host Application – Setup and Usage

How to install, run and use the PX-HAND desktop application. For features, data formats and architecture, see the [project README](../README.md#python-desktop-application).

## 1. Prerequisites

- Python **3.12 or newer** (`python --version`; you may need `python3` or `py`)
- For BLE: a Bluetooth LE adapter

## 2. Installation

```bash
cd host_app
```

**Windows (PowerShell):**

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
```

> `dbus-fast` is only needed on Linux. If its installation fails on Windows, remove that line from `requirements.txt`.

## 3. Running

From `host_app/`, with the virtual environment activated:

```bash
python -m src.main
```

**Maximize the window.** At its default size, the capture buttons and the graphs are hidden.

## 4. Quick check without hardware

1. Click **Start Sim**. Values and graphs should start moving.
2. Click **1. New Workbook (.xlsx)**.
3. Click **2. Play**, wait a few seconds, then click **Stop**.
4. Click **3. Merge Workbook (.csv)**.

Both files are written to `host_app/data/`.

## 5. Connecting to the board

**UART:** choose the port (use **Refresh** if it is missing) and baud rate, then click **Connect Serial**.

**Bluetooth LE:** click **Scan BLE**, select the board (default name `HAND_SENSOR`), then click **Connect BLE**. Wait for the status bar to show `Connected to ...`.

## 6. Recording a trial

1. Connect a data source.
2. Fill in **Name**, **DOB**, **Age** (required), **Desc**, **Movement**, **Finger** and **Sensor position**.
3. Click **1. New Workbook (.xlsx)**. Use one workbook per subject.
4. Click **2. Play**. The same button pauses and resumes.
5. Click **Stop** to save. Samples are only written to disk at this point.
6. For another movement, finger or position, change the fields and repeat steps 4–5.
7. Click **3. Merge Workbook (.csv)** to summarize the active workbook.

## 7. Troubleshooting

| Symptom | What to do |
| --- | --- |
| `No module named 'src'` | Run `python -m src.main` from `host_app/`, not `python src/main.py`. |
| `No module named` followed by a library name | Activate `.venv` and reinstall the dependencies. |
| `No module named 'tkinter'` | Install Tkinter |
| Serial port cannot be opened | Close other programs using it. On Linux: `sudo usermod -a -G dialout $USER`, then log in again. |
| Serial connected, but no values | The current firmware sends binary data over USB, which the app does not decode. Use Bluetooth LE. |
| `Device '...' not found via BLE` | Check that the board is powered and advertising, and that Bluetooth is on. On macOS, allow Bluetooth access for the terminal. |
| `Create a new workbook for a different patient.` | Click **New Workbook** before recording another subject. |
| `Save failed: ... Samples retained` | Close the workbook in Excel and click **Stop** again. |
| **Merge Workbook** is disabled | Stop the capture. At least one sample must have been saved. |

## 8. Development

Run the automated tests from `host_app/`:

```bash
python -m unittest discover -s tests -v
```

Keep UI code separate from services, put settings in `src/config.py`, add new dependencies to `requirements.txt`, and do not commit `.venv/` or `data/`.
