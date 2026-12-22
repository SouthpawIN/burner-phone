#!/bin/sh
# Wait for the approved emulator transport, then verify its AVD before shell access.

set -eu

script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
expected_name=${1:-burner-test}
serial=${2:-emulator-5554}

adb devices -l
adb -s "$serial" wait-for-device
if ! "$script_dir/verify_emulator_target.sh" "$expected_name" "$serial"; then
    exit 1
fi

while [ "$(adb -s "$serial" shell getprop sys.boot_completed | tr -d '\r')" != 1 ]; do
    sleep 2
done
adb -s "$serial" shell getprop ro.build.version.release
