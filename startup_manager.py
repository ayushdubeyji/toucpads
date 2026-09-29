"""
Windows Startup & Reboot Persistence Manager for MPR121 Nexus.
Enables running the Nexus backend service automatically on Windows boot.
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


LNK_FILENAME = "MPR121_Nexus_Autostart.lnk"
REG_SUBKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
REG_VALUE_NAME = "MPR121_Nexus_Autostart"


def is_startup_enabled():
    """Checks if autostart exists in Startup folder or Windows Registry."""
    vbs_path = os.path.join(STARTUP_FOLDER, VBS_FILENAME)
    bat_path = os.path.join(STARTUP_FOLDER, BAT_FILENAME)
    lnk_path = os.path.join(STARTUP_FOLDER, LNK_FILENAME)
    if os.path.exists(vbs_path) or os.path.exists(bat_path) or os.path.exists(lnk_path):
        return True
    try:
        import winreg
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY, 0, winreg.KEY_READ)
        val, _ = winreg.QueryValueEx(key, REG_VALUE_NAME)
        winreg.CloseKey(key)
        return bool(val)
    except Exception:
        return False


def enable_startup(silent=False):
    """
    Installs triple-redundant autostart launchers (VBS, BAT, and LNK) into Windows Startup.
    Runs reliably upon reboot without compilation errors.
    """
    try:
        os.makedirs(STARTUP_FOLDER, exist_ok=True)
        server_py = get_server_path()
        python_exe = get_pythonw_path()
        project_dir = os.path.dirname(server_py)

        vbs_path = os.path.join(STARTUP_FOLDER, VBS_FILENAME)
        bat_path = os.path.join(STARTUP_FOLDER, BAT_FILENAME)
        lnk_path = os.path.join(STARTUP_FOLDER, LNK_FILENAME)
        
        extra_arg = " --no-browser" if silent else ""

        # 1. Bulletproof VBScript runner using Chr(34) to avoid quotation errors
        vbs_content = (
            'Set WshShell = CreateObject("WScript.Shell")\r\n'
            f'WshShell.CurrentDirectory = "{project_dir}"\r\n'
            f'cmd = Chr(34) & "{python_exe}" & Chr(34) & " " & Chr(34) & "{server_py}" & Chr(34)'
            + (f' & " {extra_arg.strip()}"\r\n' if extra_arg else '\r\n')
            + 'WshShell.Run cmd, 0, False\r\n'
        )
        with open(vbs_path, "w", encoding="utf-8") as f:
            f.write(vbs_content)

        # 2. Native Windows Batch launcher as secondary fallback
        bat_content = (
            "@echo off\r\n"
            f'cd /d "{project_dir}"\r\n'
            f'start "" "{python_exe}" "{server_py}"{extra_arg}\r\n'
        )
        with open(bat_path, "w", encoding="utf-8") as f:
            f.write(bat_content)

        # 3. Native Windows Shell Shortcut (.lnk)
        try:
            ps_cmd = (
                f'$WshShell = New-Object -ComObject WScript.Shell; '
                f'$Shortcut = $WshShell.CreateShortcut("{lnk_path}"); '
                f'$Shortcut.TargetPath = "{python_exe}"; '
                f'$Shortcut.Arguments = "{server_py}{extra_arg}"; '
                f'$Shortcut.WorkingDirectory = "{project_dir}"; '
                f'$Shortcut.WindowStyle = 7; '
                f'$Shortcut.Save()'
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps_cmd], check=False, capture_output=True)
        except Exception as lnk_err:
            logger.warning(f"Optional .lnk shortcut creation skipped: {lnk_err}")

        # 4. Windows Registry Run Key for maximum boot persistence
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY, 0, winreg.KEY_SET_VALUE)
            reg_cmd = f'"{python_exe}" "{server_py}"{extra_arg}'
            winreg.SetValueEx(key, REG_VALUE_NAME, 0, winreg.REG_SZ, reg_cmd)
            winreg.CloseKey(key)
        except Exception as reg_err:
            logger.warning(f"Optional Registry Run key skipped: {reg_err}")

        logger.info(f"Startup launchers installed in: {STARTUP_FOLDER} and Registry")
        return True, "Autostart on reboot successfully enabled"
    except Exception as e:
        logger.error(f"Failed to enable startup: {e}")
        return False, str(e)


def disable_startup():
    """Removes the autostart launchers from Windows Startup folder and Registry."""
    try:
        vbs_path = os.path.join(STARTUP_FOLDER, VBS_FILENAME)
        bat_path = os.path.join(STARTUP_FOLDER, BAT_FILENAME)
        lnk_path = os.path.join(STARTUP_FOLDER, LNK_FILENAME)
        for p in (vbs_path, bat_path, lnk_path):
            if os.path.exists(p):
                try:
                    os.remove(p)
                except Exception:
                    pass
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, REG_SUBKEY, 0, winreg.KEY_SET_VALUE)
            winreg.DeleteValue(key, REG_VALUE_NAME)
            winreg.CloseKey(key)
        except Exception:
            pass
        return True, "Autostart on reboot disabled"
    except Exception as e:
        logger.error(f"Failed to disable startup: {e}")
        return False, str(e)
