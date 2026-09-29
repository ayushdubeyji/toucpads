"""
Configuration & Profile Manager for MPR121 Nexus Application Suite.
Persists pad mappings, hardware settings, and custom profiles to config.json.
"""

import copy
import json
import logging
import os

logger = logging.getLogger("NexusConfig")
CONFIG_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")

DEFAULT_PADS = [
    {
        "id": 0,
        "name": "Copy",
        "action": {"type": "shortcut", "combo": ["ctrl", "c"], "label": "Copy (Ctrl+C)"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 1,
        "name": "Paste",
        "action": {"type": "shortcut", "combo": ["ctrl", "v"], "label": "Paste (Ctrl+V)"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 2,
        "name": "Cut",
        "action": {"type": "shortcut", "combo": ["ctrl", "x"], "label": "Cut (Ctrl+X)"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 3,
        "name": "Undo",
        "action": {"type": "shortcut", "combo": ["ctrl", "z"], "label": "Undo (Ctrl+Z)"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 4,
        "name": "Desktop",
        "action": {"type": "shortcut", "combo": ["win", "d"], "label": "Show Desktop (Win+D)"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 5,
        "name": "Task View",
        "action": {"type": "shortcut", "combo": ["win", "tab"], "label": "Task View (Win+Tab)"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 6,
        "name": "Snip Tool",
        "action": {"type": "shortcut", "combo": ["win", "shift", "s"], "label": "Screenshot (Win+Shift+S)"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 7,
        "name": "Vol +",
        "action": {"type": "media", "command": "volume_up", "label": "Volume Up"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 8,
        "name": "Vol -",
        "action": {"type": "media", "command": "volume_down", "label": "Volume Down"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 9,
        "name": "Play / Pause",
        "action": {"type": "media", "command": "play_pause", "label": "Play / Pause"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 10,
        "name": "Calculator",
        "action": {"type": "app", "path": "calc.exe", "args": "", "label": "Launch Calculator"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    },
    {
        "id": 11,
        "name": "Notepad",
        "action": {"type": "app", "path": "notepad.exe", "args": "", "label": "Launch Notepad"},
        "color": "#39ff14",
        "sensitivity": 55,
        "threshold": 45
    }
]

PROFILES = {
    "Productivity": copy.deepcopy(DEFAULT_PADS),
    "Media Deck": [
        {"id": 0, "name": "Mute", "action": {"type": "media", "command": "volume_mute", "label": "Mute / Unmute"}},
        {"id": 1, "name": "Vol -", "action": {"type": "media", "command": "volume_down", "label": "Volume Down"}},
        {"id": 2, "name": "Vol +", "action": {"type": "media", "command": "volume_up", "label": "Volume Up"}},
        {"id": 3, "name": "Prev", "action": {"type": "media", "command": "prev_track", "label": "Previous Track"}},
        {"id": 4, "name": "Play/Pause", "action": {"type": "media", "command": "play_pause", "label": "Play / Pause"}},
        {"id": 5, "name": "Next", "action": {"type": "media", "command": "next_track", "label": "Next Track"}},
        {"id": 6, "name": "Browser", "action": {"type": "open_url", "url": "https://youtube.com", "label": "Open YouTube"}},
        {"id": 7, "name": "Spotify", "action": {"type": "app", "path": "spotify.exe", "label": "Spotify"}},
        {"id": 8, "name": "Lock PC", "action": {"type": "shortcut", "combo": ["win", "l"], "label": "Lock Workstation"}},
        {"id": 9, "name": "Desktop", "action": {"type": "shortcut", "combo": ["win", "d"], "label": "Show Desktop"}},
        {"id": 10, "name": "Terminal", "action": {"type": "app", "path": "wt.exe", "label": "Windows Terminal"}},
        {"id": 11, "name": "Sleep Timer", "action": {"type": "script", "command": "shutdown /s /t 3600", "script_type": "cmd", "label": "1hr Sleep Timer"}}
    ],
    "Developer": [
        {"id": 0, "name": "Git Status", "action": {"type": "script", "command": "powershell -Command \"git status; pause\"", "script_type": "powershell", "label": "Git Status"}},
        {"id": 1, "name": "VS Code", "action": {"type": "app", "path": "code", "label": "Open VS Code"}},
        {"id": 2, "name": "Terminal", "action": {"type": "app", "path": "wt.exe", "label": "Windows Terminal"}},
        {"id": 3, "name": "Task Mgr", "action": {"type": "shortcut", "combo": ["ctrl", "shift", "esc"], "label": "Task Manager"}},
        {"id": 4, "name": "Copy", "action": {"type": "shortcut", "combo": ["ctrl", "c"], "label": "Copy"}},
        {"id": 5, "name": "Paste", "action": {"type": "shortcut", "combo": ["ctrl", "v"], "label": "Paste"}},
        {"id": 6, "name": "Select All", "action": {"type": "shortcut", "combo": ["ctrl", "a"], "label": "Select All"}},
        {"id": 7, "name": "Undo", "action": {"type": "shortcut", "combo": ["ctrl", "z"], "label": "Undo"}},
        {"id": 8, "name": "Redo", "action": {"type": "shortcut", "combo": ["ctrl", "y"], "label": "Redo"}},
        {"id": 9, "name": "Localhost", "action": {"type": "open_url", "url": "http://localhost:8000", "label": "Nexus Dashboard"}},
        {"id": 10, "name": "Webhook Ping", "action": {"type": "webhook", "url": "http://localhost:8000/api/status", "method": "GET", "label": "Ping Server"}},
        {"id": 11, "name": "Clean Cache", "action": {"type": "script", "command": "powershell -Command \"Write-Host Cache Cleaned; Start-Sleep 1\"", "script_type": "powershell", "label": "Clean Cache"}}
    ]
}

DEFAULT_CONFIG = {
    "version": "1.0",
    "com_port": "AUTO",
    "baud_rate": 115200,
    "touch_threshold": 45,
    "debounce_ms": 250,
    "run_on_startup": True,
    "active_profile": "Productivity",
    "pads": copy.deepcopy(DEFAULT_PADS),
    "profiles": PROFILES
}


class ConfigManager:
    def __init__(self, file_path=CONFIG_PATH):
        self.file_path = file_path
        self.config = self.load()

    def load(self):
        """Loads configuration from JSON file or returns defaults."""
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    # Merge with default structure to prevent missing keys
                    merged = copy.deepcopy(DEFAULT_CONFIG)
                    merged.update(loaded)
                    if "pads" not in loaded or len(loaded["pads"]) != 12:
                        merged["pads"] = copy.deepcopy(DEFAULT_PADS)
                    else:
                        for p in merged["pads"]:
                            if "sensitivity" not in p:
                                p["sensitivity"] = 55
                            if "threshold" not in p:
                                p["threshold"] = max(5, min(95, 100 - p["sensitivity"]))
                    return merged
            except Exception as e:
                logger.error(f"Error loading config from {self.file_path}: {e}")

        # If file doesn't exist, create it with defaults
        cfg = copy.deepcopy(DEFAULT_CONFIG)
        self.save(cfg)
        return cfg

    def save(self, config=None):
        """Saves current configuration to JSON file."""
        if config is not None:
            self.config = config
        try:
            with open(self.file_path, "w", encoding="utf-8") as f:
                json.dump(self.config, f, indent=2)
            return True
        except Exception as e:
            logger.error(f"Failed to save config to {self.file_path}: {e}")
            return False

    def get_pad(self, pad_id: int):
        """Gets configuration for a specific pad (0-11)."""
        pads = self.config.get("pads", [])
        for pad in pads:
            if pad.get("id") == pad_id:
                if "sensitivity" not in pad:
                    pad["sensitivity"] = 55
                if "threshold" not in pad:
                    pad["threshold"] = max(5, min(95, 100 - pad["sensitivity"]))
                return pad
        return {
            "id": pad_id,
            "name": f"Pad {pad_id}",
            "sensitivity": 55,
            "threshold": 45,
            "action": {"type": "none", "label": "None"}
        }

    def update_pad(self, pad_id: int, pad_data: dict):
        """Updates configuration for a specific pad."""
        pads = self.config.get("pads", [])
        found = False
        for i, pad in enumerate(pads):
            if pad.get("id") == pad_id:
                if "sensitivity" not in pad_data:
                    pad_data["sensitivity"] = pad.get("sensitivity", 55)
                    if "threshold" not in pad_data:
                        pad_data["threshold"] = pad.get("threshold", max(5, min(95, 100 - pad_data["sensitivity"])))
                else:
                    if "threshold" not in pad_data:
                        pad_data["threshold"] = max(5, min(95, 100 - pad_data["sensitivity"]))

                pad_data["id"] = pad_id
                pads[i] = pad_data
                found = True
                break
        if not found:
            pad_data["id"] = pad_id
            if "sensitivity" not in pad_data:
                pad_data["sensitivity"] = 55
            if "threshold" not in pad_data:
                pad_data["threshold"] = max(5, min(95, 100 - pad_data["sensitivity"]))
            pads.append(pad_data)
        self.config["pads"] = pads
        active_prof = self.config.get("active_profile")
        if "profiles" in self.config and active_prof in self.config["profiles"]:
            self.config["profiles"][active_prof] = copy.deepcopy(self.config["pads"])
        return self.save()

    def update_pad_sensitivity(self, pad_id: int, sensitivity: int, threshold: int = None):
        """Updates sensitivity and threshold for a specific pad."""
        if threshold is None:
            threshold = max(5, min(95, 100 - sensitivity))
        pads = self.config.get("pads", [])
        found = False
        for i, pad in enumerate(pads):
            if pad.get("id") == pad_id:
                pads[i]["sensitivity"] = sensitivity
                pads[i]["threshold"] = threshold
                found = True
                break
        if not found:
            pads.append({
                "id": pad_id,
                "name": f"Pad {pad_id}",
                "sensitivity": sensitivity,
                "threshold": threshold,
                "action": {"type": "none", "label": "None"}
            })
        self.config["pads"] = pads
        active_prof = self.config.get("active_profile")
        if "profiles" in self.config and active_prof in self.config["profiles"]:
            self.config["profiles"][active_prof] = copy.deepcopy(self.config["pads"])
        return self.save()

    def set_active_profile(self, profile_name: str):
        """Switches pad assignments to a named profile."""
        profiles = self.config.get("profiles", PROFILES)
        if profile_name in profiles:
            pads = copy.deepcopy(profiles[profile_name])
            for p in pads:
                if "sensitivity" not in p:
                    p["sensitivity"] = 55
                if "threshold" not in p:
                    p["threshold"] = max(5, min(95, 100 - p["sensitivity"]))
            self.config["pads"] = pads
            self.config["active_profile"] = profile_name
            self.save()
            return True, f"Loaded profile: {profile_name}"
        return False, f"Profile '{profile_name}' not found"

    def save_current_as_profile(self, profile_name: str):
        """Saves current pad layout as a new profile."""
        if "profiles" not in self.config:
            self.config["profiles"] = copy.deepcopy(PROFILES)
        self.config["profiles"][profile_name] = copy.deepcopy(self.config["pads"])
        self.config["active_profile"] = profile_name
        self.save()
        return True, f"Saved profile: {profile_name}"
