"""
MPR121 Nexus Application Suite - Main Server
FastAPI + WebSocket + Serial Background Engine + Windows Automation
"""

import asyncio
import copy
import json
import logging
import os
import sys

# Ensure Python standard DLL directories are always loaded for _ssl / cryptography
py_dir = os.path.dirname(sys.executable)
py_dlls = os.path.join(py_dir, "DLLs")
for d in (py_dir, py_dlls):
    if os.path.exists(d):
        try:
            os.add_dll_directory(d)
        except (AttributeError, OSError):
            pass
        if d not in os.environ.get("PATH", ""):
            os.environ["PATH"] = d + os.pathsep + os.environ.get("PATH", "")

# Eagerly initialize SSL before third-party frameworks to avoid pythonw.exe initialization failure
try:
    import ssl
except Exception:
    pass

import webbrowser
from typing import List, Optional

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel

import actions
from config_manager import ConfigManager
import startup_manager
from serial_worker import SerialWorker

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(name)s] %(levelname)s: %(message)s")
logger = logging.getLogger("NexusServer")

app = FastAPI(title="MPR121 Nexus Controller", version="1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize configuration manager
config_mgr = ConfigManager()

# Connected WebSocket clients
active_websockets: List[WebSocket] = []
event_loop = None


async def broadcast_ws(message: dict):
    """Sends JSON message to all connected WebSocket clients."""
    disconnected = []
    for ws in active_websockets:
        try:
            await ws.send_json(message)
        except Exception:
            disconnected.append(ws)
    for ws in disconnected:
        if ws in active_websockets:
            active_websockets.remove(ws)


def on_telemetry_event(data: dict):
    """Callback from SerialWorker thread when new sensor data arrives."""
    if event_loop and active_websockets:
        asyncio.run_coroutine_threadsafe(broadcast_ws(data), event_loop)


def on_serial_event(event_data: dict):
    """Callback from SerialWorker when a touch or device status event occurs."""
    if event_loop and active_websockets:
        asyncio.run_coroutine_threadsafe(broadcast_ws(event_data), event_loop)


def dispatch_pad_action(action: dict):
    """Executes the action on Windows host."""
    return actions.execute_action(action)


# Initialize Serial Worker
serial_worker = SerialWorker(
    config_manager=config_mgr,
    action_dispatcher=dispatch_pad_action,
    on_telemetry=on_telemetry_event,
    on_event=on_serial_event
)


# Pydantic models
class PadUpdateModel(BaseModel):
    id: Optional[int] = None
    name: str = ""
    action: dict
    color: str = "#39ff14"
    sensitivity: Optional[int] = None
    threshold: Optional[int] = None


class PadSensitivityModel(BaseModel):
    sensitivity: int
    threshold: int = None


class ProfileLoadModel(BaseModel):
    name: str


class ProfileSaveModel(BaseModel):
    name: str


class StartupToggleModel(BaseModel):
    enable: bool


class PortConfigModel(BaseModel):
    port: str


# API Routes
@app.get("/api/status")
async def get_status():
    """Returns system status, device connection, and startup persistence state."""
    return {
        "status": "online",
        "device_connected": serial_worker.connected,
        "com_port": serial_worker.current_port,
        "active_profile": config_mgr.config.get("active_profile", "Default"),
        "autostart_enabled": startup_manager.is_startup_enabled(),
        "pad_count": len(config_mgr.config.get("pads", []))
    }


@app.get("/api/config")
async def get_config():
    """Returns the full configuration."""
    cfg = copy.deepcopy(config_mgr.config)
    cfg["autostart_enabled"] = startup_manager.is_startup_enabled()
    return cfg


@app.post("/api/config")
async def save_config(new_config: dict):
    """Saves entire configuration object."""
    if config_mgr.save(new_config):
        await broadcast_ws({"type": "config_updated", "config": new_config})
        return {"success": True, "message": "Configuration saved"}
    raise HTTPException(status_code=500, detail="Failed to save configuration")


@app.post("/api/pads/{pad_id}")
async def update_pad(pad_id: int, pad_data: PadUpdateModel):
    """Updates a single pad's configuration."""
    if pad_id < 0 or pad_id > 11:
        raise HTTPException(status_code=400, detail="Pad ID must be between 0 and 11")
    
    pad_dict = {k: v for k, v in pad_data.model_dump().items() if v is not None}
    pad_dict["id"] = pad_id
    success = config_mgr.update_pad(pad_id, pad_dict)
    if success:
        saved_pad = config_mgr.get_pad(pad_id)
        await broadcast_ws({"type": "pad_updated", "pad": saved_pad})
        return {"success": True, "pad": saved_pad}
    raise HTTPException(status_code=500, detail="Failed to update pad")


@app.post("/api/pads/{pad_id}/sensitivity")
async def update_pad_sensitivity(pad_id: int, data: PadSensitivityModel):
    """Updates sensitivity & trigger threshold for a specific pad."""
    if pad_id < 0 or pad_id > 11:
        raise HTTPException(status_code=400, detail="Pad ID must be between 0 and 11")

    sens = max(5, min(95, data.sensitivity))
    thresh = data.threshold if data.threshold is not None else max(5, min(95, 100 - sens))

    success = config_mgr.update_pad_sensitivity(pad_id, sens, thresh)
    if success:
        pad_cfg = config_mgr.get_pad(pad_id)
        await broadcast_ws({
            "type": "pad_sensitivity_updated",
            "pad_id": pad_id,
            "sensitivity": sens,
            "threshold": thresh,
            "pad": pad_cfg
        })
        return {"success": True, "pad_id": pad_id, "sensitivity": sens, "threshold": thresh}
    raise HTTPException(status_code=500, detail="Failed to update pad sensitivity")


@app.post("/api/trigger/{pad_id}")
async def trigger_pad(pad_id: int):
    """Manually triggers the action configured for a specific pad."""
    if pad_id < 0 or pad_id > 11:
        raise HTTPException(status_code=400, detail="Pad ID must be between 0 and 11")

    pad_cfg = config_mgr.get_pad(pad_id)
    action = pad_cfg.get("action", {})
    success, message = actions.execute_action(action)
    
    event_info = {
        "type": "touch_event",
        "pad_id": pad_id,
        "name": pad_cfg.get("name", f"Pad {pad_id}"),
        "action": action,
        "success": success,
        "message": message,
        "manual": True
    }
    await broadcast_ws(event_info)
    return event_info


@app.get("/api/profiles")
async def get_profiles():
    """Returns list of saved profiles."""
    profiles = config_mgr.config.get("profiles", {})
    return {
        "active_profile": config_mgr.config.get("active_profile", "Default"),
        "profiles": list(profiles.keys())
    }


@app.post("/api/profiles/load")
async def load_profile(data: ProfileLoadModel):
    """Loads a named profile."""
    success, msg = config_mgr.set_active_profile(data.name)
    if success:
        await broadcast_ws({"type": "profile_loaded", "name": data.name, "pads": config_mgr.config["pads"]})
        return {"success": True, "message": msg, "pads": config_mgr.config["pads"]}
    raise HTTPException(status_code=404, detail=msg)


@app.post("/api/profiles/save")
async def save_profile(data: ProfileSaveModel):
    """Saves the current pad layout as a new profile."""
    success, msg = config_mgr.save_current_as_profile(data.name)
    if success:
        return {"success": True, "message": msg}
    raise HTTPException(status_code=500, detail=msg)


@app.get("/api/system/startup")
async def get_startup_status():
    """Checks whether autostart on reboot is enabled."""
    return {"enabled": startup_manager.is_startup_enabled()}


@app.post("/api/system/startup")
async def toggle_startup(data: StartupToggleModel):
    """Enables or disables autostart on Windows reboot."""
    if data.enable:
        ok, msg = startup_manager.enable_startup(silent=True)
    else:
        ok, msg = startup_manager.disable_startup()
    
    if ok:
        config_mgr.config["run_on_startup"] = data.enable
        config_mgr.save()
        await broadcast_ws({"type": "startup_status", "enabled": data.enable})
        return {"success": True, "enabled": data.enable, "message": msg}
    raise HTTPException(status_code=500, detail=msg)


@app.post("/api/device/reconnect")
async def reconnect_device():
    """Forces the serial worker to close and scan for the device."""
    serial_worker._close_serial()
    return {"success": True, "message": "Serial reconnect initiated"}


@app.get("/api/ports")
async def get_available_ports():
    """Lists all available COM ports on the system."""
    import serial.tools.list_ports
    ports = []
    for p in serial.tools.list_ports.comports():
        ports.append({
            "device": p.device,
            "description": p.description or "",
            "hwid": p.hwid or "",
            "is_rp2040": "2E8A:101F" in (p.hwid or "").upper() or "CIRCUITPYTHON" in (p.description or "").upper() or "RP2040" in (p.description or "").upper()
        })
    return {
        "ports": ports,
        "current_port": serial_worker.current_port,
        "configured_port": config_mgr.config.get("com_port", "AUTO")
    }


@app.post("/api/device/port")
async def set_device_port(data: PortConfigModel):
    """Sets preferred COM port and reconnects."""
    config_mgr.config["com_port"] = data.port
    config_mgr.save()
    serial_worker._close_serial()
    await broadcast_ws({"type": "port_configured", "port": data.port})
    return {"success": True, "port": data.port}


# WebSocket Endpoint
@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    active_websockets.append(websocket)
    try:
        # Send initial status & config
        await websocket.send_json({
            "type": "init",
            "connected": serial_worker.connected,
            "port": serial_worker.current_port,
            "config": config_mgr.config,
            "autostart": startup_manager.is_startup_enabled()
        })
        while True:
            # Keep alive and handle any incoming client messages
            msg = await websocket.receive_text()
            try:
                client_data = json.loads(msg)
                if client_data.get("action") == "ping":
                    await websocket.send_json({"type": "pong"})
                elif client_data.get("action") == "trigger":
                    pad_id = int(client_data.get("pad_id", 0))
                    pad_cfg = config_mgr.get_pad(pad_id)
                    actions.execute_action(pad_cfg.get("action", {}))
                elif client_data.get("action") == "set_sensitivity":
                    pad_id = int(client_data.get("pad_id", 0))
                    sens = int(client_data.get("sensitivity", 55))
                    sens = max(5, min(95, sens))
                    thresh = int(client_data.get("threshold", 100 - sens))
                    thresh = max(5, min(95, thresh))
                    if config_mgr.update_pad_sensitivity(pad_id, sens, thresh):
                        pad_cfg = config_mgr.get_pad(pad_id)
                        await broadcast_ws({
                            "type": "pad_sensitivity_updated",
                            "pad_id": pad_id,
                            "sensitivity": sens,
                            "threshold": thresh,
                            "pad": pad_cfg
                        })
            except Exception:
                pass
    except WebSocketDisconnect:
        if websocket in active_websockets:
            active_websockets.remove(websocket)


# Mount Static Dashboard Files
web_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
if os.path.exists(web_dir):
    app.mount("/static", StaticFiles(directory=web_dir), name="static")

    @app.get("/")
    async def serve_index():
        return FileResponse(os.path.join(web_dir, "index.html"))

    @app.get("/{full_path:path}")
    async def serve_file(full_path: str):
        file_path = os.path.join(web_dir, full_path)
        if os.path.isfile(file_path):
            return FileResponse(file_path)
        return FileResponse(os.path.join(web_dir, "index.html"))


@app.on_event("startup")
async def startup_event():
    global event_loop
    event_loop = asyncio.get_running_loop()
    serial_worker.start()
    logger.info("MPR121 Nexus Application Suite Online")


@app.on_event("shutdown")
async def shutdown_event():
    serial_worker.stop()
    logger.info("MPR121 Nexus Application Suite Shutdown")


if __name__ == "__main__":
    import uvicorn
    PORT = 8000
    url = f"http://localhost:{PORT}"
    print(f"Starting MPR121 Nexus Application Suite on {url}")
    
    # Auto-open browser if running directly
    if "--no-browser" not in sys.argv:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    uvicorn.run("server:app", host="0.0.0.0", port=PORT, reload=False, log_level="info")
