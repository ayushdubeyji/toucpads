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
        
        # Debounce tracking
        self.last_touched_state = [False] * 12
        self.last_trigger_time = [0.0] * 12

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
        while self.running:
            port_to_open = self.config_manager.config.get("com_port", "AUTO")
            if port_to_open == "AUTO" or not port_to_open:
                port_to_open = find_rp2040_port()

            if not port_to_open:
                self.connected = False
                self.current_port = None
                time.sleep(1.5)
                continue

            try:
                logger.info(f"Opening serial connection on {port_to_open}...")
                self.serial_port = serial.Serial(
                    port=port_to_open,
                    baudrate=self.config_manager.config.get("baud_rate", 115200),
                    timeout=0.5
                )
                self.connected = True
                self.current_port = port_to_open
                logger.info(f"Connected to {port_to_open}")

                if self.on_event:
                    self.on_event({
                        "type": "device_status",
                        "connected": True,
                        "port": port_to_open
                    })

                self._read_loop()

            except Exception as e:
                logger.warning(f"Serial port {port_to_open} error: {e}")
                self._close_serial()
                if self.on_event:
                    self.on_event({
                        "type": "device_status",
                        "connected": False,
                        "port": None,
                        "error": str(e)
                    })
                time.sleep(2.0)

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

                # Evaluate touch per pad using configured sensitivity / threshold
                touched_flags = []
                for pid in range(12):
                    pad_cfg = self.config_manager.get_pad(pid)
                    thresh = pad_cfg.get("threshold")
                    if thresh is None:
                        sens = pad_cfg.get("sensitivity", 55)
                        thresh = max(5, min(95, 100 - sens))

                    if len(prox) == 12:
                        is_down = prox[pid] >= thresh
                    elif "touched" in data and len(data["touched"]) == 12:
                        is_down = bool(data["touched"][pid])
                    else:
                        is_down = False
                    touched_flags.append(is_down)

                now = time.time()
                active_events = []

                # Edge trigger detection
                for pad_id in range(12):
                    is_down = touched_flags[pad_id]
                    was_down = self.last_touched_state[pad_id]

                    if is_down and not was_down:
                        # Pressed edge
                        self.last_touched_state[pad_id] = True
                        debounce_sec = max(0.25, self.config_manager.config.get("debounce_ms", 300) / 1000.0)
                        if (now - self.last_trigger_time[pad_id]) >= debounce_sec:
                            self.last_trigger_time[pad_id] = now
                            pad_cfg = self.config_manager.get_pad(pad_id)
                            action = pad_cfg.get("action", {})
                            
                            # Execute action
                            exec_ok, msg = False, "No dispatcher"
                            if self.action_dispatcher:
                                exec_ok, msg = self.action_dispatcher(action)
                            
                            event_info = {
                                "type": "touch_event",
                                "pad_id": pad_id,
                                "name": pad_cfg.get("name", f"Pad {pad_id}"),
                                "action": action,
                                "success": exec_ok,
                                "message": msg,
                                "timestamp": time.strftime("%H:%M:%S")
                            }
                            active_events.append(event_info)
                            if self.on_event:
                                self.on_event(event_info)

                    elif not is_down and was_down:
                        # Released edge
                        self.last_touched_state[pad_id] = False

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
                logger.error(f"Read error: {e}")
                break

        self._close_serial()
