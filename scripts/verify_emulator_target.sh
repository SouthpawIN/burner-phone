#!/bin/sh
# Verify that the selected ADB serial belongs to the expected AVD.

expected_name=${1:-burner-test}
serial=${2:-emulator-5554}

if ! avd_output=$(adb -s "$serial" emu avd name 2>&1); then
    echo "Refusing device action: could not identify $serial" >&2
    exit 1
fi

first_name=$(printf '%s\n' "$avd_output" | awk '
    NR == 1 { sub(/\r$/, ""); print; exit }
')
if [ "$first_name" != "$expected_name" ]; then
    echo "Refusing device action: $serial is '$first_name', expected '$expected_name'" >&2
    exit 1
fi
