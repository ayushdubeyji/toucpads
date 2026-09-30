"""
Action Dispatcher & Windows System Integration for MPR121 Nexus
Handles keyboard macros, clipboard commands, media controls, app launching,
shell scripts, and HTTP webhooks.
"""

import ctypes
import ctypes.wintypes
import json
import logging
import os
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

logger = logging.getLogger("NexusActions")
user32 = ctypes.WinDLL("user32", use_last_error=True)

# SendInput structures — more reliable than keybd_event across processes
class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk",         ctypes.wintypes.WORD),
        ("wScan",       ctypes.wintypes.WORD),
        ("dwFlags",     ctypes.wintypes.DWORD),
        ("time",        ctypes.wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(ctypes.wintypes.ULONG)),
    ]

class _INPUT_UNION(ctypes.Union):
    _fields_ = [("ki", KEYBDINPUT), ("_pad", ctypes.c_byte * 28)]

class INPUT(ctypes.Structure):
    _fields_ = [("type", ctypes.wintypes.DWORD), ("_u", _INPUT_UNION)]

INPUT_KEYBOARD = 1
# VKs that need KEYEVENTF_EXTENDEDKEY
_EXTENDED_VKS = {
    0x5B, 0x5C,  # LWIN, RWIN
    0x21, 0x22, 0x23, 0x24,  # PGUP, PGDN, END, HOME
    0x25, 0x26, 0x27, 0x28,  # arrow keys
    0x2D, 0x2E,              # INSERT, DELETE
    0xA3, 0xA5,              # RCTRL, RALT
    0xAD, 0xAE, 0xAF,        # media mute/vol
    0xB0, 0xB1, 0xB2, 0xB3, # media next/prev/stop/play
}

# Set SendInput signature for correct ctypes marshalling
user32.SendInput.argtypes = [ctypes.wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = ctypes.wintypes.UINT

# Virtual-Key Codes
VK_MAP = {
    # Modifiers
    "ctrl": 0x11, "control": 0x11, "lctrl": 0xA2, "rctrl": 0xA3,
    "shift": 0x10, "lshift": 0xA0, "rshift": 0xA1,
    "alt": 0x12, "lalt": 0xA4, "ralt": 0xA5,
    "win": 0x5B, "windows": 0x5B, "cmd": 0x5B, "super": 0x5B, "meta": 0x5B, "lwin": 0x5B, "rwin": 0x5C,
    
    # Common standard keys
    "enter": 0x0D, "return": 0x0D, "esc": 0x1B, "escape": 0x1B,
    "space": 0x20, "tab": 0x09, "backspace": 0x08, "bksp": 0x08,
    "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "ins": 0x2D,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pgup": 0x21, "pagedown": 0x22, "pgdn": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "capslock": 0x14, "caps": 0x14, "numlock": 0x90, "scrolllock": 0x91,
    "prtscn": 0x2C, "printscreen": 0x2C, "snapshot": 0x2C, "pause": 0x13, "break": 0x13,
    
    # Media keys
    "volume_mute": 0xAD, "mute": 0xAD,
    "volume_down": 0xAE, "voldown": 0xAE,
    "volume_up": 0xAF, "volup": 0xAF,
    "next_track": 0xB0, "next": 0xB0,
    "prev_track": 0xB1, "prev": 0xB1,
    "media_stop": 0xB2, "stop": 0xB2,
    "play_pause": 0xB3, "playpause": 0xB3, "play": 0xB3,

    # OEM & Punctuation
    "+": 0xBB, "plus": 0xBB,
    "-": 0xBD, "minus": 0xBD,
    "=": 0xBB, "equals": 0xBB,
    ",": 0xBC, "comma": 0xBC,
    ".": 0xBE, "period": 0xBE, "dot": 0xBE,
    "/": 0xBF, "slash": 0xBF,
    "\\": 0xDC, "backslash": 0xDC,
    ";": 0xBA, "semicolon": 0xBA,
    "'": 0xDE, "quote": 0xDE, "singlequote": 0xDE,
    "`": 0xC0, "backquote": 0xC0, "tilde": 0xC0,
    "[": 0xDB, "openbracket": 0xDB,
    "]": 0xDD, "closebracket": 0xDD,

    # Numpad keys (0-9, math ops)
    "numpad0": 0x60, "num0": 0x60, "numpad1": 0x61, "num1": 0x61,
    "numpad2": 0x62, "num2": 0x62, "numpad3": 0x63, "num3": 0x63,
    "numpad4": 0x64, "num4": 0x64, "numpad5": 0x65, "num5": 0x65,
    "numpad6": 0x66, "num6": 0x66, "numpad7": 0x67, "num7": 0x67,
    "numpad8": 0x68, "num8": 0x68, "numpad9": 0x69, "num9": 0x69,
    "numpad_multiply": 0x6A, "multiply": 0x6A,
    "numpad_add": 0x6B,
    "numpad_subtract": 0x6D,
    "numpad_decimal": 0x6E,
    "numpad_divide": 0x6F,
}

# Add standard letters A-Z (0x41 - 0x5A)
for c in range(ord('A'), ord('Z') + 1):
    VK_MAP[chr(c).lower()] = c

# Add numbers 0-9 (0x30 - 0x39)
for n in range(ord('0'), ord('9') + 1):
    VK_MAP[chr(n)] = n

# Add Function keys F1-F12 (0x70 - 0x7B)
for f in range(1, 13):
    VK_MAP[f"f{f}"] = 0x70 + (f - 1)

KEYEVENTF_EXTENDEDKEY = 0x0001
KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_UNICODE = 0x0004
DETACHED_PROCESS = 0x00000008
CREATE_NEW_PROCESS_GROUP = 0x00000200



def _make_key_input(vk: int, key_up: bool) -> INPUT:
    flags = KEYEVENTF_KEYUP if key_up else 0
    if vk in _EXTENDED_VKS:
        flags |= KEYEVENTF_EXTENDEDKEY
    scan = user32.MapVirtualKeyW(vk, 0)
    ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=flags, time=0, dwExtraInfo=None)
    inp = INPUT(type=INPUT_KEYBOARD)
    inp._u.ki = ki
    return inp


def _ensure_input_desktop():
    """Attaches current thread to the interactive input desktop so keys reach foreground windows."""
    try:
        h_desk = user32.OpenInputDesktop(0, False, 0x01FF)
        if h_desk:
            user32.SetThreadDesktop(h_desk)
            user32.CloseDesktop(h_desk)
    except Exception as e:
        logger.debug(f"OpenInputDesktop notice: {e}")


def press_key_combination(keys: list):
    """Presses a sequence of keys simultaneously, then releases in reverse order."""
    _ensure_input_desktop()
    vk_list = []
    for k in keys:
        k_norm = str(k).strip().lower()
        if k_norm in VK_MAP:
            vk_list.append(VK_MAP[k_norm])
        else:
            logger.warning(f"Unknown key: {k}")

    if not vk_list:
        return False

    # Key down
    for vk in vk_list:
        scan = user32.MapVirtualKeyW(vk, 0)
        flags = 0
        if vk in _EXTENDED_VKS:
            flags |= KEYEVENTF_EXTENDEDKEY
        user32.keybd_event(vk, scan, flags, 0)
        time.sleep(0.015)

    time.sleep(0.04)

    # Key up in reverse order
    for vk in reversed(vk_list):
        scan = user32.MapVirtualKeyW(vk, 0)
        flags = KEYEVENTF_KEYUP
        if vk in _EXTENDED_VKS:
            flags |= KEYEVENTF_EXTENDEDKEY
        user32.keybd_event(vk, scan, flags, 0)
        time.sleep(0.015)

    return True




def type_text(text: str):
    """Types unicode characters directly via SendInput/keybd_event without clobbering clipboard."""
    _ensure_input_desktop()
    for char in text:
        if char == '\r':
            continue
        elif char == '\n':
            press_key_combination(["enter"])
        elif char == '\t':
            press_key_combination(["tab"])
        else:
            code = ord(char)
            user32.keybd_event(0, code, KEYEVENTF_UNICODE, 0)
            user32.keybd_event(0, code, KEYEVENTF_UNICODE | KEYEVENTF_KEYUP, 0)
            time.sleep(0.001)
    return True


_spawned_processes = []


def _track_proc(p):
    global _spawned_processes
    _spawned_processes = [proc for proc in _spawned_processes if proc.poll() is None]
    _spawned_processes.append(p)


def launch_application(path: str, args: str = ""):
    """Launches an application asynchronously without blocking."""
    # Attempt native Windows ShellExecute (os.startfile) first if no args
    if hasattr(os, "startfile") and not args:
        try:
            os.startfile(path)
            return True, f"Launched: {path}"
        except Exception:
            pass

    cmd = [path]
    if args:
        cmd.extend(args.split())
    try:
        proc = subprocess.Popen(
            cmd,
            shell=True,
            creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        )
        _track_proc(proc)
        return True, f"Launched: {path}"
    except Exception as e:
        logger.error(f"Failed to launch app {path}: {e}")
        return False, str(e)


def run_script(command: str, script_type: str = "powershell"):
    """Runs a shell command or script in the background."""
    try:
        if script_type == "powershell":
            cmd = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command]
        elif script_type == "cmd":
            cmd = ["cmd.exe", "/c", command]
        elif script_type == "python":
            import sys
            if os.path.isfile(command):
                cmd = [sys.executable, command]
            else:
                cmd = [sys.executable, "-c", command]
        else:
            cmd = command

        proc = subprocess.Popen(
            cmd,
            shell=True,
            creationflags=DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
        )
        _track_proc(proc)
        return True, f"Script triggered ({script_type})"
    except Exception as e:
        logger.error(f"Failed to run script: {e}")
        return False, str(e)


def send_webhook(url: str, method: str = "POST", headers: dict = None, body: str = None):
    """Sends an HTTP webhook in a background thread."""
    def _worker():
        try:
            req_headers = {"User-Agent": "MPR121-Nexus/1.0"}
            if headers:
                req_headers.update(headers)
            
            data = None
            if body and method.upper() in ("POST", "PUT", "PATCH"):
                data = body.encode("utf-8")
                if "Content-Type" not in req_headers:
                    req_headers["Content-Type"] = "application/json"

            req = urllib.request.Request(url, data=data, headers=req_headers, method=method.upper())
            with urllib.request.urlopen(req, timeout=5) as response:
                status = response.getcode()
                logger.info(f"Webhook {url} returned status {status}")
        except Exception as e:
            logger.error(f"Webhook {url} failed: {e}")

    thread = threading.Thread(target=_worker, daemon=True)
    thread.start()
    return True, f"Webhook sent to {url}"


def execute_action(action: dict):
    """
    Main dispatcher for pad actions.
    Supported types:
      - 'shortcut': {'combo': ['ctrl', 'c'], 'label': 'Copy'}
      - 'type_text': {'text': 'Hello world'}
      - 'media': {'command': 'volume_up' | 'play_pause' | ...}
      - 'app': {'path': 'calc.exe', 'args': ''}
      - 'script': {'command': 'dir', 'script_type': 'powershell'}
      - 'webhook': {'url': 'http://...', 'method': 'POST', 'body': '...'}
      - 'open_url': {'url': 'https://google.com'}
      - 'none'
    """
    if not action or not isinstance(action, dict):
        return False, "Invalid action"

    action_type = action.get("type", "none").lower()
    label = action.get("label", action_type)

    try:
        if action_type == "none":
            return True, "No action assigned"

        elif action_type == "shortcut":
            combo = action.get("combo", [])
            if isinstance(combo, str):
                combo = [c.strip() for c in combo.split("+")]
            press_key_combination(combo)
            return True, f"Executed hotkey: {' + '.join(combo).upper()}"

        elif action_type == "type_text":
            text = action.get("text", "")
            type_text(text)
            return True, f"Typed text ({len(text)} chars)"

        elif action_type == "media":
            cmd = action.get("command", "volume_up").lower()
            if cmd in VK_MAP:
                press_key_combination([cmd])
                return True, f"Media command: {cmd}"
            return False, f"Unknown media command: {cmd}"

        elif action_type == "app":
            path = action.get("path", "")
            args = action.get("args", "")
            return launch_application(path, args)

        elif action_type == "script":
            cmd = action.get("command", "")
            stype = action.get("script_type", "powershell")
            return run_script(cmd, stype)

        elif action_type == "webhook":
            url = action.get("url", "")
            method = action.get("method", "POST")
            headers = action.get("headers", {})
            body = action.get("body", "")
            return send_webhook(url, method, headers, body)

        elif action_type == "open_url":
            import webbrowser
            url = action.get("url", "")
            webbrowser.open(url)
            return True, f"Opened URL: {url}"

        else:
            return False, f"Unrecognized action type: {action_type}"

    except Exception as e:
        logger.error(f"Error executing action {label}: {e}")
        return False, str(e)
