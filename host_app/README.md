# Host Application – User Interface

## 1. Overview

The host application provides a graphical user interface (GUI) for configuring experiments, managing data acquisition and exporting experimental measurements.

This document describes how to set up the development environment and run the application.

## 2. Prerequisites

Make sure the following tools are installed:

- Python 3
- pip
- Tkinter
- Git (for version control)

To verify your Python installation:

```bash
python --version
```

Depending on your operating system, you may need to use `python3` or `py` instead of `python`.

## 3. Development Environment Setup

Navigate to the host application directory:

```bash
cd host_app
```

### 3.1. Create a virtual environment

Using a virtual environment is recommended to isolate project dependencies.

**Windows:**

```powershell
python -m venv .venv
.venv\Scripts\activate
```

**Linux / macOS:**

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3.2. Install dependencies

Once the virtual environment is activated, install all required dependencies:

```bash
python -m pip install -r requirements.txt
```

## 4. Running the Application

From the `host_app` directory, with the virtual environment activated, run:

```bash
python -m src.main
```

The graphical user interface should open automatically.

## 5. Development Guidelines

When contributing to the application:

- Keep the UI components separated from the application logic.
- Use centralized configuration whenever possible instead of hardcoded values.
- Update `requirements.txt` when introducing new external dependencies.
- Do not commit the virtual environment (`.venv`) or generated data files.
- Test the application after introducing new features or modifying existing ones.
- Keep this documentation updated when changing the application structure or execution process.

## 6. Troubleshooting

| Issue | Solution |
|---|---|
| Python command not found | Verify the Python installation and PATH configuration. |
| ModuleNotFoundError | Activate the virtual environment and reinstall the dependencies. |
| Tkinter not available | Verify the Tkinter installation. On Debian/Ubuntu, install `python3-tk`. |
| Application fails to start | Make sure you are running the command from the `host_app` directory. |

## 7. Deactivating the Virtual Environment

Once you have finished working on the application, you can deactivate the virtual environment:

```bash
deactivate
```