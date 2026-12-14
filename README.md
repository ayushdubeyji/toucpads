# MPR121 Nexus

A low-latency 12-channel capacitive touch macro pad and telemetry suite built on a Waveshare RP2040-Zero, an MPR121 proximity sensor, and a FastAPI + WebSocket Windows automation host. It streams 25 Hz electrode proximity deltas over USB serial, applies dual-stage hardware and host-side Schmitt hysteresis, and dispatches Windows hotkeys, Unicode text, media keys, scripts, apps, and HTTP webhooks from a real-time web HUD.

![CircuitPython](https://img.shields.io/badge/CircuitPython-9.1.1-blue?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688?logo=fastapi&logoColor=white)
![Python](https://img.shields.io/badge/Python-3.10+-3776AB?logo=python&logoColor=white)
![Platform](https://img.shields.io/badge/Platform-Windows-0078D6?logo=windows&logoColor=white)
![Hardware](https://img.shields.io/badge/MCU-RP2040--Zero%20%2B%20MPR121-green)

## Demo

<!-- TODO: Add demo.gif or hardware photo here -->

## System Architecture

```mermaid
flowchart LR
    subgraph Hardware ["RP2040-Zero + MPR121 (25 Hz)"]
        MPR["MPR121 12-Ch Sensor<br/>0x5B-0x5E HW Filter"] -->|I2C GP0/GP1| RP["RP2040-Zero<br/>firmware/code.py"]
    end

    RP -->|USB CDC Serial<br/>115200 baud JSON| SW["SerialWorker<br/>serial_worker.py"]

    subgraph Host ["Windows Host Engine (FastAPI :8000)"]
        SW -->|Schmitt Hysteresis +<br/>2-Frame Debounce| ACT["Action Dispatcher<br/>actions.py"]
        SW -->|Telemetry & Events| WS["FastAPI + WebSocket<br/>server.py"]
        CFG["ConfigManager<br/>config.json"] <--> SW
        CFG <--> WS
        SM["StartupManager<br/>VBS + HKCU Run"] <--> WS
    end

    ACT -->|user32 SendInput /<br/>keybd_event| WIN["Windows Desktop<br/>Hotkeys & Media"]
    ACT -->|Detached Popen /<br/>urllib| EXT["Apps, Scripts &<br/>HTTP Webhooks"]
    WS <-->|ws://localhost:8000/ws<br/>REST /api/*| UI["Web HUD<br/>web/index.html + app.js"]
```

- **Dual-Stage Noise Immunity**: The firmware configures the MPR121 hardware registers (`0x5B`–`0x5E`) for 3-sample touch/release debouncing and baseline filtering, while `serial_worker.py` layers a host-side Schmitt trigger (`release_thresh = max(3, int(thresh * 0.8))`), 2-frame consecutive confirmation, and a >=250 ms per-pad cooldown.
- **USB Replug & Port Recovery**: `find_rp2040_port()` matches VID:PID `2E8A:101F` (or `CIRCUITPYTHON`/`RP2040` descriptors while excluding Espressif `303A:`). On `FileNotFoundError` or disconnect, `SerialWorker` falls back to `AUTO` scanning with exponential backoff (2 s to 30 s).
- **Desktop-Aware Windows Automation**: `actions.py` calls `OpenInputDesktop` / `SetThreadDesktop` before `user32.keybd_event` so synthetic keystrokes reach foreground windows, and spawns apps/scripts with `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` so child processes outlive the server.
- **Detached Autostart Persistence**: `startup_manager.py` writes a hidden `wscript.exe` VBScript launcher (`MPR121_Nexus_Autostart.vbs`) to the Windows Startup folder alongside an `HKCU\...\Run` registry fallback, launching `server.py --no-browser` without a console window.

## Hardware & Tech Stack

| Component | Role | Interface / Notes |
| --- | --- | --- |
| Waveshare RP2040-Zero | Microcontroller & USB-Serial bridge | CircuitPython `9.1.1`, USB VID:PID `2E8A:101F`, 115200 baud |
| MPR121 | 12-channel capacitive touch & proximity IC | I2C (`GP0` SDA, `GP1` SCL), `adafruit_mpr121` |
| Capacitive Electrodes (x12) | Touch / proximity macro pads (CH0–CH11) | Configurable per-pad sensitivity (5–95) & threshold |

**Firmware & Provisioning**
- CircuitPython 9.x (`adafruit_mpr121.mpy`, `adafruit_hid`, `adafruit_bus_device`)
- `autoflash.ps1` (BOOTSEL `RPI-RP2` UF2 + library provisioning) and `finish_install.py`

**Backend & Host Automation**
- Python 3.10+, FastAPI, Uvicorn, WebSockets, PySerial, Pydantic
- Windows `ctypes` (`user32.dll`), `winreg`, `subprocess`, `urllib.request`

**Frontend**
- Vanilla HTML5, CSS3, ES6 JavaScript (`web/index.html`, `web/style.css`, `web/app.js`)

## Key Features

- **25 Hz Live Telemetry Stream**: Streams per-electrode `baseline - filtered` proximity deltas (`prox[0..11]`) and touch states over USB serial and broadcasts them over `/ws` to the web HUD.
- **Per-Pad Schmitt Hysteresis & Sensitivity**: Independent 5–95 sensitivity sliders per pad (default `threshold = 100 - sensitivity`) with real-time WebSocket sync (`set_sensitivity`) and disk persistence in `config.json`.
- **8 Host Action Types**: Dispatches `shortcut` (with live hotkey recorder and OEM/extended VK support), `type_text` (Unicode via `KEYEVENTF_UNICODE`), `media`, `app`, `script` (`powershell`, `cmd`, `python`), `webhook` (async HTTP), `open_url`, and `none`.
- **Switchable Pad Profiles**: Ships with `Productivity`, `Media Deck`, and `Developer` presets plus custom profile creation via `/api/profiles/save`.
- **Self-Healing Serial Connection**: Automatic COM port discovery (`2E8A:101F`), manual port override, and automatic recovery when the RP2040-Zero is unplugged or re-enumerated.
- **Optional Standalone HID Mode**: `firmware/code.py` includes a `STANDALONE_HID` toggle for direct USB HID `Keyboard` / `ConsumerControl` output without the host server.

## Project Structure

```text
mpr121_experiment/
├── firmware/
│   └── code.py             # CircuitPython MPR121 reader, HW register config, 25 Hz JSON streamer
├── web/
│   ├── index.html          # Nexus HUD layout (12-pad array, inspector, theme toggle)
│   ├── app.js              # WebSocket client, live telemetry bars, hotkey recorder, REST calls
│   └── style.css           # Light & Cyberpunk Dark HUD styles
├── server.py               # FastAPI app, REST endpoints, /ws server, static file mount (:8000)
├── serial_worker.py        # RP2040 COM auto-scan, reconnect backoff, Schmitt hysteresis & debounce
├── actions.py              # Windows user32 keybd_event, detached process, script & webhook dispatcher
├── config_manager.py       # JSON persistence, default 12-pad layout, Productivity/Media/Dev profiles
├── config.json             # Active runtime configuration and saved profiles
├── startup_manager.py      # Windows Startup folder VBScript + HKCU Run registry persistence
├── serve.py                # CLI wrapper forwarding arguments to server.py
├── start_nexus.bat         # Windows launcher (checks/installs deps, starts server.py)
├── autoflash.ps1           # End-to-end RP2040-Zero CircuitPython 9.1.1 + library flasher
├── finish_install.py       # Fetches latest Adafruit 9.x bundle and copies libs + code.py to D:\
└── test_nexus.py           # Unit & FastAPI TestClient suite (config, startup, actions, API, WS)
```

## Getting Started

### Prerequisites
- Windows 10/11
- Python 3.10+ with `pip`
- Waveshare RP2040-Zero wired to an MPR121 breakout over I2C

### 1. Clone & Install Dependencies

```powershell
git clone https://github.com/ayushdubeyji/toucpads.git
cd toucpads
pip install fastapi uvicorn websockets pyserial
```

> Configuration is stored in `config.json` (no `.env` file or environment variables are required).

### 2. Flash the RP2040-Zero

Hold the **BOOT** button on the RP2040-Zero while plugging it into USB so it mounts as `RPI-RP2`, then run:

```powershell
.\autoflash.ps1
```

This flashes CircuitPython `9.1.1` (`waveshare_rp2040_zero`), installs `adafruit_mpr121.mpy`, `adafruit_hid`, and `adafruit_bus_device`, and copies `firmware/code.py` to `CIRCUITPY`.

### 3. Run the Host Suite

```powershell
# Interactive launch (opens http://localhost:8000)
python server.py

# Or use the batch launcher
.\start_nexus.bat

# Headless launch (used by autostart)
python server.py --no-browser
```

### 4. Run Tests

```powershell
python -m unittest test_nexus.py
```

## Pinout / API / Configuration Reference

### Hardware Pinout & Serial Link

| Signal | RP2040-Zero Pin | MPR121 Pin / Value | Notes |
| --- | --- | --- | --- |
| I2C SDA | `GP0` (`board.GP0`) | `SDA` | Capacitive sensor data |
| I2C SCL | `GP1` (`board.GP1`) | `SCL` | Capacitive sensor clock |
| USB CDC | USB-C | `115200` baud | VID:PID `2E8A:101F`, 40 ms loop (25 Hz) |

### MPR121 Register Defaults (`firmware/code.py`)

| Register | Value | Purpose |
| --- | --- | --- |
| `0x5B` | `0x33` | Hardware debounce: 3 touch samples, 3 release samples |
| `0x5C` | `0x10` | Filter Config 1: 16-sample baseline, 16 uA charge current |
| `0x5D` | `0x24` | Filter Config 2: 0.5 us charge time, 4-sample ESI, 16 ms period |
| `0x5E` | `0x8F` | Electrode Config: auto-config enabled, all 12 channels (`CH0`–`CH11`) active |

### REST & WebSocket API (`http://localhost:8000`)

| Endpoint | Method | Description |
| --- | --- | --- |
| `/api/status` | `GET` | Server health, `device_connected`, `com_port`, `active_profile`, `autostart_enabled` |
| `/api/config` | `GET` / `POST` | Read or overwrite full `config.json` state |
| `/api/pads/{pad_id}` | `POST` | Update name, color, action, sensitivity, or threshold for pad `0`–`11` |
| `/api/pads/{pad_id}/sensitivity` | `POST` | Update per-pad `sensitivity` (clamped `5`–`95`) and `threshold` |
| `/api/trigger/{pad_id}` | `POST` | Manually dispatch a pad's configured action |
| `/api/profiles` | `GET` | List saved profile names and current `active_profile` |
| `/api/profiles/load` | `POST` | Switch active layout (`{"name": "..."}`) |
| `/api/profiles/save` | `POST` | Save current 12-pad layout as a named profile |
| `/api/ports` | `GET` | Enumerate system COM ports and flag RP2040 devices |
| `/api/device/port` | `POST` | Set preferred COM port (`"AUTO"` or `"COMx"`) and reconnect |
| `/api/device/reconnect` | `POST` | Force `SerialWorker` to close and re-scan USB ports |
| `/api/system/startup` | `GET` / `POST` | Query or toggle Windows Startup VBScript + Registry persistence |
| `/ws` | `WS` | Real-time telemetry (`telemetry`), `touch_event`, `device_status`, `ping`, `trigger`, `set_sensitivity` |

## Challenges Solved & Lessons Learned

- **Ghost Touches & ESD Spikes**: Raw capacitive deltas jitter near the threshold boundary. Combining MPR121 hardware register filtering (`0x5B`–`0x5E`) with host-side Schmitt hysteresis (`release_thresh = 0.8 * thresh`) and a 2-frame confirmation counter eliminated false triggers on release and transient noise spikes.
- **Windows USB Re-Enumeration & `pythonw.exe` SSL Issues**: Unplugging/replugging the RP2040-Zero often raised `FileNotFoundError` when reopening a stale COM handle, and running headless via `wscript.exe` broke `_ssl` DLL loading. `serial_worker.py` now catches missing-port errors to revert to `AUTO` VID:PID scanning, and `server.py` registers Python's `DLLs` directory via `os.add_dll_directory()` before importing FastAPI.
- **Detached Background Execution**: Launching FastAPI from a terminal or UI button caused child processes and the server itself to die when the shell closed. `startup_manager.py` delegates execution to `wscript.exe` with window style `0`, and `actions.py` uses `DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP` plus `OpenInputDesktop` so hotkeys and apps work reliably across sessions.

## Author

- Website: [https://ayushdubey.tech](https://ayushdubey.tech)
- GitHub: [https://github.com/ayushdubeyji](https://github.com/ayushdubeyji)
