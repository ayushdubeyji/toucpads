import time
import board
import busio
import json
import usb_hid
from adafruit_hid.keyboard import Keyboard
from adafruit_hid.keycode import Keycode
from adafruit_hid.consumer_control import ConsumerControl
from adafruit_hid.consumer_control_code import ConsumerControlCode
import adafruit_mpr121

# Setup I2C for RP2040 Zero (GP1 = SCL, GP0 = SDA)
def setup_sensor():
    while True:
        try:
            i2c_bus = busio.I2C(board.GP1, board.GP0)
            sensor = adafruit_mpr121.MPR121(i2c_bus)
            
            # Configure MPR121 built-in hardware debounce & filtering
            # Standard Adafruit MPR121 allows setting per-channel touch/release thresholds
            # Lower release threshold than touch threshold creates hardware Schmitt hysteresis
            for ch in range(12):
                try:
                    sensor[ch].threshold = 12       # Hardware touch threshold (default is 12)
                    sensor[ch].release_threshold = 6 # Hardware release threshold (hysteresis)
                except Exception:
                    pass
            
            # Write directly to MPR121 registers for maximum noise immunity if I2C available
            # 0x5B (Debounce register): 3 samples for touch, 3 samples for release
            try:
                # ECR register must be 0x00 to edit filter configurations
                sensor._write_register_byte(0x5E, 0x00) # Stop mode
                # Debounce touch (bits 0-2) and release (bits 4-6): 3 consecutive samples = 0x33
                sensor._write_register_byte(0x5B, 0x33)
                # Filter Configuration 1 (0x5C): 16 samples baseline, 16uA charge current
                sensor._write_register_byte(0x5C, 0x10)
                # Filter Configuration 2 (0x5D): 0.5us charge time, 4 samples encoding, 16ms period
                sensor._write_register_byte(0x5D, 0x24)
                # Restart running mode with auto-configuration and all 12 electrodes enabled (0x8F)
                sensor._write_register_byte(0x5E, 0x8F)
            except Exception:
                pass

            return i2c_bus, sensor
        except Exception as e:
            time.sleep(1.0)

i2c, mpr121 = setup_sensor()

# Standalone HID mode (enabled only if not managed by host Nexus Suite)
STANDALONE_HID = False

if STANDALONE_HID:
    try:
        kbd = Keyboard(usb_hid.devices)
        cc = ConsumerControl(usb_hid.devices)
    except Exception:
        kbd = None
        cc = None

touched_state = [False] * 12

print("MPR121 Nexus Sensor Streamer Online")

while True:
    try:
        data = {"prox": [], "touched": []}
        
        for i in range(12):
            baseline = mpr121.baseline_data(i)
            filtered = mpr121.filtered_data(i)
            diff = max(0, baseline - filtered)
            data["prox"].append(diff)
            
            is_touched = mpr121[i].value
            data["touched"].append(1 if is_touched else 0)
            
            if STANDALONE_HID and kbd and cc:
                if is_touched and not touched_state[i]:
                    touched_state[i] = True
                    if i == 0:
                        cc.send(ConsumerControlCode.VOLUME_INCREMENT)
                    elif i == 1:
                        cc.send(ConsumerControlCode.VOLUME_DECREMENT)
                    elif i == 2:
                        cc.send(ConsumerControlCode.PLAY_PAUSE)
                elif not is_touched and touched_state[i]:
                    touched_state[i] = False
                    
        # Stream JSON packet over USB Serial
        print(json.dumps(data))
    except Exception:
        # Recover if I2C bus temporarily dropped or glitched
        try:
            i2c, mpr121 = setup_sensor()
        except Exception:
            pass
        time.sleep(0.1)
        
    # 25 updates per second (40ms)
    time.sleep(0.04)
