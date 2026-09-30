"""
Windows Startup & Reboot Persistence Manager for MPR121 Nexus.
Strategy:
  1. VBScript in Startup folder  → hidden window, fully detached from any terminal
  2. Registry HKCU Run key       → fallback / secondary layer
Both survive reboot. VBScript launcher is the primary because it hides the
console and creates a process detached from any parent shell.
"""

import os
import sys
import subprocess
import logging

logger = logging.getLogger("NexusStartup")

STARTUP_FOLDER = os.path.join(
    os.environ.get("APPDATA", ""),
    r"Microsoft\Windows\Start Menu\Programs\Startup"
)
VBS_FILENAME  = "MPR121_Nexus_Autostart.vbs"
REG_SUBKEY    = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_VALUE     = "MPR121_Nexus_Autostart"


def get_server_path():
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "server.py")


def get_python_path():
    return sys.executable


def _vbs_path():
    return os.path.join(STARTUP_FOLDER, VBS_FILENAME)


def is_startup_enabled():
    if os.path.exists(_vbs_path()):
        return True
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY, 0, winreg.KEY_READ)
        val, _ = winreg.QueryValueEx(key, REG_VALUE)
        winreg.CloseKey(key)
        return bool(val)
    except Exception:
        return False


def launch_background():
    """
    Spawn the server as a fully detached hidden process (no console).
    Called by the UI's 'Start Server' button so closing the terminal doesn't kill it.
    """
    server_py  = get_server_path()
    python_exe = get_python_path()
    project_dir = os.path.dirname(server_py)

    vbs = (
        'Set sh = CreateObject("WScript.Shell")\r\n'
        f'sh.CurrentDirectory = "{project_dir}"\r\n'
        f'cmd = Chr(34) & "{python_exe}" & Chr(34)'
        f' & " " & Chr(34) & "{server_py}" & Chr(34) & " --no-browser"\r\n'
        'sh.Run cmd, 0, False\r\n'
    )
    tmp_vbs = os.path.join(project_dir, "_nexus_launch_tmp.vbs")
    try:
        with open(tmp_vbs, "w", encoding="utf-8") as f:
            f.write(vbs)
        subprocess.Popen(
            ["wscript.exe", tmp_vbs],
            creationflags=0x00000008,  # DETACHED_PROCESS
            close_fds=True
        )
        return True
    except Exception as e:
        logger.error(f"launch_background failed: {e}")
        return False


def enable_startup(silent=False):
    """
    Install autostart launchers:
    1. VBScript in Startup folder (hidden, detached — survives terminal close)
    2. Registry Run key (belt-and-suspenders backup)
    """
    try:
        server_py   = get_server_path()
        python_exe  = get_python_path()
        project_dir = os.path.dirname(server_py)
        os.makedirs(STARTUP_FOLDER, exist_ok=True)

        # 1. VBScript launcher — window style 0 = hidden, False = don't wait
        #    wscript.exe runs this on login; the python process it spawns is
        #    completely detached from any shell/terminal.
        vbs = (
            'Set sh = CreateObject("WScript.Shell")\r\n'
            f'sh.CurrentDirectory = "{project_dir}"\r\n'
            f'cmd = Chr(34) & "{python_exe}" & Chr(34)'
            f' & " " & Chr(34) & "{server_py}" & Chr(34) & " --no-browser"\r\n'
            'sh.Run cmd, 0, False\r\n'
        )
        with open(_vbs_path(), "w", encoding="utf-8") as f:
            f.write(vbs)
        logger.info(f"VBScript launcher written to {_vbs_path()}")

        # 2. Registry Run key as secondary layer
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY, 0, winreg.KEY_SET_VALUE)
            winreg.SetValueEx(key, REG_VALUE, 0, winreg.REG_SZ,
                              f'wscript.exe "{_vbs_path()}"')
            winreg.CloseKey(key)
        except Exception as reg_err:
            logger.warning(f"Registry key skipped: {reg_err}")

        return True, "Autostart enabled (survives terminal close & reboot)"

    except Exception as e:
        logger.error(f"enable_startup failed: {e}")
        return False, str(e)


def disable_startup():
    """Remove VBScript and Registry entries."""
    try:
        vbs = _vbs_path()
        if os.path.exists(vbs):
            os.remove(vbs)

        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY, 0, winreg.KEY_SET_VALUE)
            try:
                winreg.DeleteValue(key, REG_VALUE)
            except FileNotFoundError:
                pass
            winreg.CloseKey(key)
        except Exception:
            pass

        return True, "Autostart on reboot disabled"
    except Exception as e:
        logger.error(f"disable_startup failed: {e}")
        return False, str(e)
