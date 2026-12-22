import py_compile
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import yaml

from backends.device_base import DeviceConfig
from backends.emulator_backend import resolve_emulator_serial
from phone_agent import PhoneAgent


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

    def test_example_config_keeps_the_original_termux_default(self):
        config = yaml.safe_load((PROJECT_ROOT / "config.example.yaml").read_text())
        self.assertEqual(config["device_type"], "termux")
        self.assertNotIn("adb_serial", config)

    def test_macos_quickstart_has_a_dedicated_emulator_config(self):
        quickstart = (PROJECT_ROOT / "MACOS_EMULATOR_QUICKSTART.md").read_text()
        self.assertIn("config.macos-emulator.yaml", quickstart)
        self.assertIn('adb_serial: "emulator-5554"', quickstart)

    def _phone_agent(self, serial=None):
        return PhoneAgent(
            device_config=DeviceConfig(
                name="test", device_type="emulator", adb_serial=serial
            )
        )

    def test_screenshot_uses_default_emulator_serial(self):
        with tempfile.TemporaryDirectory() as directory, patch(
            "subprocess.run",
            return_value=SimpleNamespace(returncode=0, stdout=b"PNG"),
        ) as run:
            agent = self._phone_agent()
            output = Path(directory) / "screen.png"

            self.assertTrue(agent.screenshot(str(output)))
            captured = output.read_bytes()

        self.assertEqual(
            run.call_args.args[0],
            ["adb", "-s", "emulator-5554", "exec-out", "screencap", "-p"],
        )
        self.assertEqual(captured, b"PNG")

    def test_screenshot_uses_custom_emulator_serial(self):
        with tempfile.TemporaryDirectory() as directory, patch(
            "subprocess.run",
            return_value=SimpleNamespace(returncode=0, stdout=b"PNG"),
        ) as run:
            agent = self._phone_agent("emulator-5556")
            output = Path(directory) / "screen.png"

            self.assertTrue(agent.screenshot(str(output)))

        self.assertEqual(run.call_args.args[0][2], "emulator-5556")

    def test_screenshot_does_not_retry_unqualified_when_target_is_unavailable(self):
        with tempfile.TemporaryDirectory() as directory, patch(
            "subprocess.run",
            return_value=SimpleNamespace(returncode=1, stdout=b""),
        ) as run:
            agent = self._phone_agent("emulator-5599")

            self.assertFalse(agent.screenshot(str(Path(directory) / "screen.png")))

        self.assertEqual(run.call_count, 1)
        self.assertEqual(run.call_args.args[0][0:3], ["adb", "-s", "emulator-5599"])

    def test_tap_and_swipe_use_the_emulator_backend_serial(self):
        with patch(
            "subprocess.run",
            return_value=SimpleNamespace(returncode=0, stdout=b""),
        ) as run:
            agent = self._phone_agent("emulator-5558")

            self.assertTrue(agent.tap(10, 20))
            self.assertTrue(agent.swipe(10, 20, 30, 40, duration=500))

        self.assertEqual(
            run.call_args_list[0].args[0],
            ["adb", "-s", "emulator-5558", "shell", "input", "tap", "10", "20"],
        )
        self.assertEqual(
            run.call_args_list[1].args[0],
            [
                "adb",
                "-s",
                "emulator-5558",
                "shell",
                "input",
                "swipe",
                "10",
                "20",
                "30",
                "40",
                "500",
            ],
        )

    def test_device_config_preserves_legacy_positional_ssh_key(self):
        config = DeviceConfig("test", "termux", None, 8022, 5555, "key")
        self.assertEqual(config.ssh_key, "key")
        self.assertIsNone(config.adb_serial)

    def test_emulator_preserves_explicit_tcp_endpoint(self):
        config = DeviceConfig(
            "test", "emulator", ip_address="127.0.0.1", adb_port=62001
        )
        self.assertEqual(resolve_emulator_serial(config), "127.0.0.1:62001")


if __name__ == "__main__":
    unittest.main()
