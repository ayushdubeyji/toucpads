"""
Windows Startup & Reboot Persistence Manager for MPR121 Nexus.
Enables running the Nexus backend service automatically on Windows boot.
"""

import os
import sys
import logging

logger = logging.getLogger("NexusStartup")

STARTUP_FOLDER = os.path.join(
    os.environ.get("APPDATA", ""),
    r"Microsoft\Windows\Start Menu\Programs\Startup"
)
VBS_FILENAME = "MPR121_Nexus_Autostart.vbs"
BAT_FILENAME = "MPR121_Nexus_Autostart.bat"


def get_server_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")


def get_pythonw_path():
    # Attempt to locate pythonw.exe in same directory as python.exe
    py_dir = os.path.dirname(sys.executable)
    pythonw = os.path.join(py_dir, "pythonw.exe")
    if os.path.exists(pythonw):
        return pythonw
    return sys.executable


def is_startup_enabled():
    """Checks if autostart script exists in the Windows Startup folder."""
    if not os.path.exists(STARTUP_FOLDER):
        return False
    vbs_path = os.path.join(STARTUP_FOLDER, VBS_FILENAME)
    bat_path = os.path.join(STARTUP_FOLDER, BAT_FILENAME)
    return os.path.exists(vbs_path) or os.path.exists(bat_path)


def enable_startup(silent=True):
    """
    Installs an autostart launcher into the user's Windows Startup folder.
    Uses VBScript by default so it runs silently in the background with zero popups.
    """
    try:
        os.makedirs(STARTUP_FOLDER, exist_ok=True)
        server_py = get_server_path()
        python_exe = get_pythonw_path() if silent else sys.executable
        project_dir = os.path.dirname(server_py)

        vbs_path = os.path.join(STARTUP_FOLDER, VBS_FILENAME)
        
        # VBScript runner: WshShell.Run "<cmd>", 0 (hide window), False (don't wait)
        extra_args = " --no-browser" if silent else ""
        vbs_content = f'''Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "{project_dir}"
WshShell.Run """{python_exe}""" & " """{server_py}"""{extra_args}", 0, False
'''
        with open(vbs_path, "w", encoding="utf-8") as f:
            f.write(vbs_content)
        
        logger.info(f"Startup launcher installed: {vbs_path}")
        return True, "Autostart on reboot successfully enabled"
    except Exception as e:
        logger.error(f"Failed to enable startup: {e}")
        return False, str(e)


def disable_startup():
    """Removes the autostart launcher from Windows Startup folder."""
    try:
        vbs_path = os.path.join(STARTUP_FOLDER, VBS_FILENAME)
        bat_path = os.path.join(STARTUP_FOLDER, BAT_FILENAME)
        removed = False
        if os.path.exists(vbs_path):
            os.remove(vbs_path)
            removed = True
        if os.path.exists(bat_path):
            os.remove(bat_path)
            removed = True
        return True, "Autostart on reboot disabled"
    except Exception as e:
        logger.error(f"Failed to disable startup: {e}")
        return False, str(e)
