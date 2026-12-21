import py_compile
import unittest
from pathlib import Path

import yaml

from backends.device_base import DeviceConfig
from backends.emulator_backend import resolve_emulator_serial


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class ProjectHealthTests(unittest.TestCase):
    def test_all_project_python_files_compile(self):
        python_files = sorted(
            path
            for path in PROJECT_ROOT.rglob("*.py")
            if ".git" not in path.parts and ".venv" not in path.parts
        )
        self.assertGreater(len(python_files), 0)
        for path in python_files:
            with self.subTest(path=path.relative_to(PROJECT_ROOT)):
                py_compile.compile(str(path), doraise=True)

    def test_requirements_include_runtime_imports(self):
        requirements = (PROJECT_ROOT / "requirements.txt").read_text().lower()
        self.assertIn("pyyaml", requirements)
        self.assertIn("paramiko", requirements)

    def test_default_emulator_targets_emulator_serial(self):
        config = DeviceConfig(name="test", device_type="emulator")
        self.assertEqual(resolve_emulator_serial(config), "emulator-5554")

    def test_explicit_emulator_serial_wins(self):
        config = DeviceConfig(
            name="test", device_type="emulator", adb_serial="emulator-5556"
        )
        self.assertEqual(resolve_emulator_serial(config), "emulator-5556")

    def test_example_config_is_single_valid_emulator_config(self):
        config = yaml.safe_load((PROJECT_ROOT / "config.example.yaml").read_text())
        self.assertEqual(config["device_type"], "emulator")
        self.assertEqual(config["adb_serial"], "emulator-5554")


if __name__ == "__main__":
    unittest.main()

