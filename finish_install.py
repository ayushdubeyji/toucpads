import urllib.request
import json
import zipfile
import os
import shutil

print("Fetching latest bundle URL from GitHub API...")
api_url = "https://api.github.com/repos/adafruit/Adafruit_CircuitPython_Bundle/releases/latest"
req = urllib.request.Request(api_url, headers={'User-Agent': 'Mozilla/5.0'})
with urllib.request.urlopen(req) as response:
    data = json.loads(response.read().decode())
    
bundle_url = None
for asset in data['assets']:
    if '9.x-mpy' in asset['name'] and asset['name'].endswith('.zip'):
        bundle_url = asset['browser_download_url']
        break

if not bundle_url:
    print("Could not find the 9.x mpy bundle in the latest release.")
    exit(1)

print(f"Found bundle URL: {bundle_url}")

zip_path = "bundle.zip"
print("Downloading bundle...")
urllib.request.urlretrieve(bundle_url, zip_path)

extract_path = "bundle_extracted"
print("Extracting bundle...")
with zipfile.ZipFile(zip_path, 'r') as zip_ref:
    zip_ref.extractall(extract_path)

# Find the root folder inside the extracted zip
root_folder = os.path.join(extract_path, os.listdir(extract_path)[0], "lib")

target_lib = "D:\\lib"
if not os.path.exists(target_lib):
    os.makedirs(target_lib)

print("Copying libraries to CIRCUITPY drive (D:)...")

libs_to_copy = [
    "adafruit_mpr121.mpy",
    "adafruit_hid",
    "adafruit_bus_device"
]

for lib in libs_to_copy:
    src = os.path.join(root_folder, lib)
    dst = os.path.join(target_lib, lib)
    
    if os.path.isdir(src):
        if os.path.exists(dst):
            shutil.rmtree(dst)
        shutil.copytree(src, dst)
        print(f"Copied directory: {lib}")
    elif os.path.isfile(src):
        if os.path.exists(dst):
            os.remove(dst)
        shutil.copy2(src, dst)
        print(f"Copied file: {lib}")

print("Copying code.py...")
shutil.copy2(r"C:\Users\dell\mpr121_experiment\firmware\code.py", r"D:\code.py")

print("All done!")
