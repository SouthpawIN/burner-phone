import os
import py_compile
import subprocess
import sys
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
        self.assertIn("grep -Fxq burner-test", quickstart)
        config_section = quickstart[quickstart.index("CONFIG_PATH="):quickstart.index("## 5. Stop")]
        self.assertNotIn("awk", config_section)
        config_guard = '.venv/bin/python scripts/verify_emulator_config.py "$CONFIG_PATH"'
        self.assertIn(config_guard, config_section)
        self.assertLess(config_section.index(config_guard), config_section.index("phone_agent.py --config"))
        self.assertGreaterEqual(
            quickstart.count("if ! scripts/verify_emulator_target.sh burner-test emulator-5554; then"),
            2,
        )

    def test_emulator_config_guard_accepts_reuse_and_refuses_mismatches_without_device_calls(self):
        guard = PROJECT_ROOT / "scripts" / "verify_emulator_config.py"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adb_log = root / "adb.log"
            adb = root / "adb"
            adb.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$ADB_LOG\"\n"
            )
            adb.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{root}{os.pathsep}{environment['PATH']}"
            environment["ADB_LOG"] = str(adb_log)

            cases = (
                (
                    "valid reuse",
                    "name: burner-test\ndevice_type: emulator\nadb_serial: emulator-5554\n",
                    0,
                ),
                (
                    "wrong backend with IP",
                    "name: burner-test\ndevice_type: adb\nadb_serial: emulator-5554\nip_address: 192.0.2.1\n",
                    1,
                ),
                (
                    "different full serial",
                    "name: burner-test\ndevice_type: emulator\nadb_serial: emulator-5554:62001\n",
                    1,
                ),
            )
            for label, contents, expected in cases:
                with self.subTest(label=label):
                    config = root / f"{label.replace(' ', '-')}.yaml"
                    config.write_text(contents)
                    if adb_log.exists():
                        adb_log.unlink()
                    result = subprocess.run(
                        [sys.executable, str(guard), str(config)],
                        cwd=PROJECT_ROOT,
                        env=environment,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(result.returncode, expected)
                    self.assertFalse(adb_log.exists(), result.stderr)

    def test_emulator_identity_guard_precedes_shell_cli_and_shutdown(self):
        wait_script = PROJECT_ROOT / "scripts" / "wait_for_emulator_ready.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            adb_log = root / "adb.log"
            adb = root / "adb"
            adb.write_text(
                "#!/bin/sh\n"
                "printf '%s\\n' \"$*\" >> \"$ADB_LOG\"\n"
                "case \"$*\" in\n"
                "  *' emu avd name') printf '%s\\n' \"${ADB_AVD_OUTPUT:-}\"; exit \"${ADB_STATUS:-0}\" ;;\n"
                "  *' shell getprop sys.boot_completed') printf '1\\n'; exit 0 ;;\n"
                "esac\n"
            )
            adb.chmod(0o755)
            cli = root / "phone-agent-cli"
            cli.write_text("#!/bin/sh\nprintf 'CLI %s\\n' \"$*\" >> \"$ADB_LOG\"\n")
            cli.chmod(0o755)
            launcher = root / "launcher.sh"
            launcher.write_text(
                "#!/bin/sh\n"
                f"if ! {wait_script} burner-test emulator-5554; then exit 1; fi\n"
                f"{cli} --config config.macos-emulator.yaml --list\n"
                "adb -s emulator-5554 emu kill\n"
            )
            launcher.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{root}{os.pathsep}{environment['PATH']}"
            environment["ADB_LOG"] = str(adb_log)

            for label, output, status in (("wrong", "other-avd\n", "0"), ("absent", "", "1")):
                with self.subTest(label=label):
                    if adb_log.exists():
                        adb_log.unlink()
                    environment["ADB_AVD_OUTPUT"] = output
                    environment["ADB_STATUS"] = status
                    result = subprocess.run(
                        [str(launcher)],
                        cwd=PROJECT_ROOT,
                        env=environment,
                        capture_output=True,
                        text=True,
                    )
                    self.assertNotEqual(result.returncode, 0)
                    calls = adb_log.read_text().splitlines() if adb_log.exists() else []
                    self.assertIn("-s emulator-5554 emu avd name", calls)
                    self.assertFalse(any(" shell " in call for call in calls))
                    self.assertFalse(any(call.startswith("CLI ") for call in calls))
                    self.assertFalse(any(" emu kill" in call for call in calls))

        quickstart = (PROJECT_ROOT / "MACOS_EMULATOR_QUICKSTART.md").read_text()
        identity = "if ! scripts/verify_emulator_target.sh burner-test emulator-5554; then"
        transport = "scripts/wait_for_emulator_ready.sh burner-test emulator-5554"
        self.assertIn(transport, quickstart)
        self.assertLess(quickstart.index(transport), quickstart.index("## 4. Configure"))
        self.assertLess(quickstart.index(transport), quickstart.index(identity))
        self.assertLess(
            quickstart.index(identity, quickstart.index("## 4. Configure")),
            quickstart.index("phone_agent.py --config"),
        )
        self.assertLess(
            quickstart.index(identity, quickstart.index("## 5. Stop")),
            quickstart.index("adb -s emulator-5554 emu kill"),
        )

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

    def test_non_emulator_screenshot_keeps_legacy_unqualified_adb_capture(self):
        for device_type in ("adb", "termux"):
            with self.subTest(device_type=device_type), tempfile.TemporaryDirectory() as directory:
                output = Path(directory) / "screen.png"
                with patch("phone_agent.create_backend", return_value=SimpleNamespace()), patch(
                    "subprocess.run",
                    return_value=SimpleNamespace(returncode=0, stdout=b"PNG"),
                ) as run:
                    agent = PhoneAgent(
                        device_config=DeviceConfig(name="test", device_type=device_type)
                    )

                    self.assertTrue(agent.screenshot(str(output)))

                self.assertEqual(
                    run.call_args.args[0],
                    ["adb", "exec-out", "screencap", "-p"],
                )
                self.assertEqual(output.read_bytes(), b"PNG")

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

    def test_emulator_hostname_gets_and_keeps_its_tcp_port(self):
        config = DeviceConfig(
            "test", "emulator", ip_address="emulator-host.local", adb_port=5555
        )
        self.assertEqual(resolve_emulator_serial(config), "emulator-host.local:5555")

        configured_endpoint = DeviceConfig(
            "test", "emulator", ip_address="emulator-host.local:62001"
        )
        self.assertEqual(
            resolve_emulator_serial(configured_endpoint), "emulator-host.local:62001"
        )

    def test_emulator_target_guard_accepts_only_the_exact_first_name_line(self):
        guard = PROJECT_ROOT / "scripts" / "verify_emulator_target.sh"
        with tempfile.TemporaryDirectory() as directory:
            stub_dir = Path(directory)
            adb = stub_dir / "adb"
            adb.write_text(
                "#!/bin/sh\n"
                "printf '%s' \"${ADB_AVD_OUTPUT:-}\"\n"
                "exit \"${ADB_STATUS:-0}\"\n"
            )
            adb.chmod(0o755)
            environment = os.environ.copy()
            environment["PATH"] = f"{stub_dir}{os.pathsep}{environment['PATH']}"

            cases = (
                ("burner-test\r\nOK\r\n", "0", 0),
                ("burner-test-old\r\nOK\r\n", "0", 1),
                ("", "1", 1),
            )
            for output, status, expected in cases:
                with self.subTest(output=output, status=status):
                    environment["ADB_AVD_OUTPUT"] = output
                    environment["ADB_STATUS"] = status
                    result = subprocess.run(
                        [str(guard), "burner-test", "emulator-5554"],
                        env=environment,
                        capture_output=True,
                        text=True,
                    )
                    self.assertEqual(result.returncode, expected)


if __name__ == "__main__":
    unittest.main()
