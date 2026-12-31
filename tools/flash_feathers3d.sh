#!/bin/bash
# First flash of an Unexpected Maker FeatherS3[D] (16 MB flash), over USB.
#
# It writes the bootloader, the 16 MB flash layout (tools/partitions_16MB.csv),
# and the firmware. After this once, update over WiFi like the other Feather:
# the firmware is the same file for both, and works out which it is running on.
#
# Before running: bash tools/build.sh, then put the Feather in bootloader mode
# (hold BOOT, tap RESET, let go of BOOT).
#
#   bash tools/flash_feathers3d.sh [port]        (default /dev/cu.usbmodem101)
#
# This erases nothing but what it writes. On a Feather that has run AutoFOV
# before with the 4 MB layout, the saved settings (NVS) sit at the same place in
# both layouts and are kept; the files (vibration signatures, the trend ring)
# are not, because the file area moves.

ESPTOOL=$(ls -1 "$HOME"/Library/Arduino15/packages/esp32/tools/esptool_py/*/esptool 2>/dev/null | sort -V | tail -1)
CORE=$(ls -1d "$HOME"/Library/Arduino15/packages/esp32/hardware/esp32/*/ 2>/dev/null | sort -V | tail -1)
PORT="${1:-/dev/cu.usbmodem101}"
BUILD="build/esp32.esp32.adafruit_feather_esp32s3"

cd "$(dirname "$0")/.."

[ -n "$ESPTOOL" ] || { echo "ERROR: esptool not found under ~/Library/Arduino15 — install the esp32 core."; exit 1; }
[ -f "$CORE/tools/partitions/boot_app0.bin" ] || { echo "ERROR: boot_app0.bin not found under ~/Library/Arduino15 — install the esp32 core."; exit 1; }
for f in "$BUILD/AutoFOV_V12.ino.bin" "$BUILD/AutoFOV_V12.ino.bootloader.bin"; do
    [ -f "$f" ] || { echo "ERROR: $f not found — run bash tools/build.sh first."; exit 1; }
done

set -e
TABLE="$BUILD/partitions_16MB.bin"
python3 "$CORE/tools/gen_esp32part.py" -q --flash-size 16MB tools/partitions_16MB.csv "$TABLE"

# This layout is for 16 MB of flash only. Written to the other Feather (4 MB,
# the hand-wired instrument, which shows up on the same port) it would stop it
# starting until it was flashed again the right way, so ask the chip first.
SIZE=$("$ESPTOOL" --chip esp32s3 --port "$PORT" --before no-reset --after no-reset flash-id 2>/dev/null \
       | sed -n 's/.*Detected flash size: *//p' | head -1)
if [ "$SIZE" != "16MB" ]; then
    echo "ERROR: the Feather on $PORT has ${SIZE:-an unreadable amount of} flash, not 16MB."
    echo "       This script is only for a FeatherS3[D]. For the Adafruit Feather use tools/flash_firmware_only.sh."
    echo "       (If nothing answered: is it in bootloader mode? Hold BOOT, tap RESET, let go of BOOT.)"
    exit 1
fi

echo "Flashing bootloader + 16 MB layout + otadata + firmware -> $PORT"
"$ESPTOOL" --chip esp32s3 --port "$PORT" --baud 921600 \
    --before no-reset --after hard-reset \
    write-flash --flash-size 16MB \
    0x0     "$BUILD/AutoFOV_V12.ino.bootloader.bin" \
    0x8000  "$TABLE" \
    0xe000  "$CORE/tools/partitions/boot_app0.bin" \
    0x10000 "$BUILD/AutoFOV_V12.ino.bin"
echo "Done. The serial monitor's first lines say which Feather it found and how each start-up check went."
