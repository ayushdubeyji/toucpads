"""
Serial Communication Worker for RP2040 Zero + MPR121.
Handles port auto-discovery, continuous streaming, touch edge detection,
and automatic reconnection on USB disconnects.
"""

import json
import logging
import threading
import time
import serial
import serial.tools.list_ports

logger = logging.getLogger("NexusSerial")

# RP2040 CircuitPython default USB VID:PID
RP2040_VID_PID = "2E8A:101F"


def find_rp2040_port():
    """Scans system COM ports to locate the RP2040 / CircuitPython device."""
    ports = serial.tools.list_ports.comports()
    for p in ports:
        hwid = (p.hwid or "").upper()
        desc = (p.description or "").upper()
        if RP2040_VID_PID in hwid:
            return p.device
        if "CIRCUITPYTHON" in desc or "RP2040" in desc:
            return p.device
    # If not specifically identified by HWID, check for USB Serial Device
    for p in ports:
        if "USB SERIAL" in (p.description or "").upper():
            return p.device
    return None


class SerialWorker:
    def __init__(self, config_manager, action_dispatcher=None, on_telemetry=None, on_event=None):
        self.config_manager = config_manager
        self.action_dispatcher = action_dispatcher
        self.on_telemetry = on_telemetry
        self.on_event = on_event
        
        self.running = False
        self.thread = None
        self.serial_port = None
        self.connected = False
        self.current_port = None
        
        # Anti-ghosting & Debounce tracking
        self.last_touched_state = [False] * 12
        self.last_trigger_time = [0.0] * 12
        # Require 2 consecutive frames above threshold to trigger (temporal filter)
        self.press_counter = [0] * 12
        self.release_counter = [0] * 12

    def start(self):
        """Starts the background serial worker thread."""
        if self.running:
            return
        self.running = True
        self.thread = threading.Thread(target=self._run, daemon=True, name="NexusSerialWorker")
        self.thread.start()
        logger.info("Serial worker started")

    def stop(self):
        """Stops the serial worker."""
        self.running = False
        self._close_serial()
        if self.thread:
            self.thread.join(timeout=1.0)
        logger.info("Serial worker stopped")

    def _close_serial(self):
        self.connected = False
        if self.serial_port:
            try:
                self.serial_port.close()
            except Exception:
                pass
            self.serial_port = None

    def _run(self):
        backoff = 2.0  # seconds; doubles on each failed attempt, capped at 30s
        was_connected = False

        while self.running:
            port_to_open = self.config_manager.config.get("com_port", "AUTO")
            if port_to_open == "AUTO" or not port_to_open:
                port_to_open = find_rp2040_port()

            if port_to_open != "AUTO":
                # Verify configured COM actually exists; otherwise fallback to auto-scan
                existing_ports = [p.device for p in serial.tools.list_ports.comports()]
                if port_to_open not in existing_ports:
                    logger.info(f"Configured port {port_to_open} not found – falling back to AUTO scan")
                    port_to_open = find_rp2040_port()
            if not port_to_open:
                if was_connected:
                    # Just lost connection — give Windows time to re-enumerate USB
                    logger.info("Device disconnected, waiting for USB re-enumeration…")
                    time.sleep(1.5)
                    was_connected = False
                else:
                    time.sleep(min(backoff, 30.0))
                    backoff = min(backoff * 2, 30.0)
                self.connected = False
                self.current_port = None
                continue

            try:
                logger.info(f"Opening serial connection on {port_to_open}…")
                self.serial_port = serial.Serial(
                    port=port_to_open,
                    baudrate=self.config_manager.config.get("baud_rate", 115200),
                    timeout=0.5
                )
                self.connected = True
                self.current_port = port_to_open
                was_connected = True
                backoff = 2.0  # reset on successful connect

                # Reset anti-ghost counters so stale state doesn't carry over
                self.last_touched_state = [False] * 12
                self.press_counter = [0] * 12
                self.release_counter = [0] * 12

                logger.info(f"Connected to {port_to_open}")
                if self.on_event:
                    self.on_event({
                        "type": "device_status",
                        "connected": True,
                        "port": port_to_open
                    })

                self._read_loop()

            except serial.SerialException as e:
                self._close_serial()
                err_str = str(e)
                if self.on_event:
                    self.on_event({"type": "device_status", "connected": False,
                                   "port": None, "error": err_str})
                port_gone = (
                    "FileNotFoundError" in err_str
                    or "cannot find" in err_str.lower()
                    or ", 2)" in err_str
                )
                if port_gone:
                    logger.warning(
                        f"Port {port_to_open} no longer exists - "
                        "switching to AUTO scan until device reappears"
                    )
                    self.config_manager.config["com_port"] = "AUTO"
                else:
                    logger.warning(f"Serial error on {port_to_open}: {e}")
                time.sleep(1.5)
                backoff = 2.0

            except Exception as e:
                logger.warning(f"Unexpected error on {port_to_open}: {e}")
                self._close_serial()
                if self.on_event:
                    self.on_event({"type": "device_status", "connected": False,
                                   "port": None, "error": str(e)})
                time.sleep(backoff)
                backoff = min(backoff * 2, 30.0)

    def _read_loop(self):
        buffer = ""
        touch_threshold = self.config_manager.config.get("touch_threshold", 45)
        debounce_sec = self.config_manager.config.get("debounce_ms", 250) / 1000.0

        while self.running and self.serial_port and self.serial_port.is_open:
            try:
                raw_bytes = self.serial_port.readline()
                if not raw_bytes:
                    continue
                
                line = raw_bytes.decode("utf-8", errors="ignore").strip()
                if not line or not line.startswith("{"):
                    continue

                data = json.loads(line)
                prox = data.get("prox", [])
                if len(prox) != 12:
                    continue

                # Evaluate touch per pad using Schmitt-trigger hysteresis & temporal confirmation
                touched_flags = []
                now = time.time()
                active_events = []

                for pid in range(12):
                    pad_cfg = self.config_manager.get_pad(pid)
                    thresh = pad_cfg.get("threshold")
                    if thresh is None:
                        sens = pad_cfg.get("sensitivity", 55)
                        thresh = max(5, min(95, 100 - sens))

                    # Release threshold with hysteresis (20% lower than touch threshold)
                    release_thresh = max(3, int(thresh * 0.8))

                    val = prox[pid] if len(prox) == 12 else 0
                    hardware_touched = bool(data.get("touched", [0]*12)[pid]) if "touched" in data else False

                    was_down = self.last_touched_state[pid]

                    if not was_down:
                        # Looking for touch: signal must exceed touch threshold
                        if val >= thresh or hardware_touched:
                            self.press_counter[pid] += 1
                            self.release_counter[pid] = 0
                        else:
                            self.press_counter[pid] = 0

                        # Require 2 consecutive frames to reject transient ESD/noise glitches
                        if self.press_counter[pid] >= 2:
                            self.last_touched_state[pid] = True
                            debounce_sec = max(0.25, self.config_manager.config.get("debounce_ms", 300) / 1000.0)
                            if (now - self.last_trigger_time[pid]) >= debounce_sec:
                                self.last_trigger_time[pid] = now
                                action = pad_cfg.get("action", {})
                                
                                exec_ok, msg = False, "No dispatcher"
                                if self.action_dispatcher:
                                    exec_ok, msg = self.action_dispatcher(action)
                                
                                event_info = {
                                    "type": "touch_event",
                                    "pad_id": pid,
                                    "name": pad_cfg.get("name", f"Pad {pid}"),
                                    "action": action,
                                    "success": exec_ok,
                                    "message": msg,
                                    "timestamp": time.strftime("%H:%M:%S")
                                }
                                active_events.append(event_info)
                                if self.on_event:
                                    self.on_event(event_info)
                    else:
                        # Currently touched: look for release using hysteresis (must fall below release_thresh)
                        if val < release_thresh and not hardware_touched:
                            self.release_counter[pid] += 1
                            self.press_counter[pid] = 0
                        else:
                            self.release_counter[pid] = 0

                        # Confirm release after 2 consecutive low frames
                        if self.release_counter[pid] >= 2:
                            self.last_touched_state[pid] = False

                    touched_flags.append(self.last_touched_state[pid])

                # Stream telemetry to clients
                if self.on_telemetry:
                    self.on_telemetry({
                        "type": "telemetry",
                        "prox": prox,
                        "touched": touched_flags,
                        "port": self.current_port,
                        "connected": self.connected
                    })

            except (json.JSONDecodeError, UnicodeDecodeError):
                continue
            except Exception as e:
                logger.warning(f"Serial read error on {self.current_port}: {e}")
                if self.config_manager.config.get("com_port") != "AUTO":
                    self.config_manager.config["com_port"] = "AUTO"
                if self.on_event:
                    self.on_event({
                        "type": "device_status",
                        "connected": False,
                        "port": None,
                        "error": str(e)
                    })
                break

        self._close_serial()
