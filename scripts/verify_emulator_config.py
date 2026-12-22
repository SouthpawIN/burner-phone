#!/usr/bin/env python3
"""Refuse to reuse a config unless it names the approved emulator target."""

from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from config.device_config import load_config


EXPECTED = ("emulator", "burner-test", "emulator-5554")


def verify_config(config_path: str) -> bool:
    """Load *config_path* through the project loader and check its full target."""
    try:
        config = load_config(config_path)
    except Exception as exc:
        print(f"Refusing config {config_path}: could not parse it ({exc})", file=sys.stderr)
        return False

    actual = (config.device_type, config.name, config.adb_serial)
    if actual != EXPECTED:
        print(
            f"Refusing config {config_path}: expected "
            f"(device_type, name, adb_serial) == {EXPECTED!r}, got {actual!r}",
            file=sys.stderr,
        )
        return False
    return True


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(f"usage: {Path(sys.argv[0]).name} CONFIG_PATH", file=sys.stderr)
        raise SystemExit(2)
    raise SystemExit(0 if verify_config(sys.argv[1]) else 1)
