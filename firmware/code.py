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
