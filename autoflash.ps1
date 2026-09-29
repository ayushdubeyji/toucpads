$ErrorActionPreference = "Stop"

$uf2_url = "https://downloads.circuitpython.org/bin/waveshare_rp2040_zero/en_US/adafruit-circuitpython-waveshare_rp2040_zero-en_US-9.1.1.uf2"
$bundle_url = "https://github.com/adafruit/Adafruit_CircuitPython_Bundle/releases/latest/download/adafruit-circuitpython-bundle-9.x-mpy-20240927.zip" # Using a specific recent version to be safe, or we can use the github API to get latest.
# Let's just use the known URL for the bundle:
$bundle_url = "https://github.com/adafruit/Adafruit_CircuitPython_Bundle/releases/download/20240927/adafruit-circuitpython-bundle-9.x-mpy-20240927.zip"

Write-Host "=================================================="
Write-Host ">>> WAITING FOR RP2040 ZERO (BOOTSEL MODE) <<<"
Write-Host "=================================================="
Write-Host "Please hold the BOOT button on the RP2040 Zero and plug it into USB."

$rp2_drive = $null
while ($null -eq $rp2_drive) {
    $rp2_drive = Get-WmiObject Win32_Volume | Where-Object { $_.Label -eq "RPI-RP2" }
    Start-Sleep -Seconds 1
}

$drive_letter = $rp2_drive.DriveLetter
Write-Host "Found RP2040 at $drive_letter"
Write-Host "Downloading CircuitPython UF2..."
$uf2_path = "$env:TEMP\rp2040_cp.uf2"
Invoke-WebRequest -Uri $uf2_url -OutFile $uf2_path
Write-Host "Flashing CircuitPython..."
Copy-Item $uf2_path -Destination "$drive_letter\"
Write-Host "Flashing complete. Waiting for reboot to CIRCUITPY..."

Start-Sleep -Seconds 5

$cp_drive = $null
while ($null -eq $cp_drive) {
    $cp_drive = Get-WmiObject Win32_Volume | Where-Object { $_.Label -eq "CIRCUITPY" }
    Start-Sleep -Seconds 1
}
$cp_letter = $cp_drive.DriveLetter
Write-Host "Found CIRCUITPY at $cp_letter"

Write-Host "Downloading Adafruit Library Bundle..."
$bundle_zip = "$env:TEMP\cp_bundle.zip"
Invoke-WebRequest -Uri $bundle_url -OutFile $bundle_zip
$extract_dir = "$env:TEMP\cp_bundle"
if (Test-Path $extract_dir) { Remove-Item -Recurse -Force $extract_dir }
Expand-Archive -Path $bundle_zip -DestinationPath $extract_dir -Force

$lib_dir = "$cp_letter\lib"
if (-not (Test-Path $lib_dir)) { New-Item -ItemType Directory -Path $lib_dir }

Write-Host "Installing libraries..."
$bundle_lib_path = Get-ChildItem -Path $extract_dir -Directory | Select-Object -First 1
$bundle_lib_path = "$($bundle_lib_path.FullName)\lib"

Copy-Item -Recurse -Force "$bundle_lib_path\adafruit_mpr121.mpy" -Destination $lib_dir
Copy-Item -Recurse -Force "$bundle_lib_path\adafruit_hid" -Destination $lib_dir
Copy-Item -Recurse -Force "$bundle_lib_path\adafruit_bus_device" -Destination $lib_dir

Write-Host "Uploading code.py..."
$code_path = "C:\Users\dell\mpr121_experiment\firmware\code.py"
Copy-Item $code_path -Destination "$cp_letter\code.py" -Force

Write-Host "=================================================="
Write-Host ">>> SUCCESS! DEVICE IS FLASHED AND READY! <<<"
Write-Host "=================================================="
