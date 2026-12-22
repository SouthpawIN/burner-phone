# macOS + Android Emulator Quickstart

This path uses one local Android emulator named `burner-test`. It does not require Android Studio, a physical phone, or a cloud model.

## 1. Install the host tools

Homebrew is required. The verified path uses the user-managed JDK 17 package; these commands install only missing tools:

```bash
brew list --versions openjdk@17 >/dev/null 2>&1 || brew install openjdk@17
brew list --cask android-commandlinetools >/dev/null 2>&1 || brew install --cask android-commandlinetools
brew list --versions android-platform-tools >/dev/null 2>&1 || brew install android-platform-tools
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
```

If a tool is already installed, keep that installation and continue. Do not install Android Studio for this path.

## 2. Put the SDK under the user home

Use one SDK root for every command in this guide. If you open a second shell for the emulator, repeat these exports in that shell too:

```bash
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
export ANDROID_SDK_ROOT="$HOME/Library/Android/sdk"
export ANDROID_HOME="$ANDROID_SDK_ROOT"
export PATH="$JAVA_HOME/bin:$ANDROID_SDK_ROOT/cmdline-tools/latest/bin:$ANDROID_SDK_ROOT/platform-tools:$ANDROID_SDK_ROOT/emulator:$PATH"
mkdir -p "$ANDROID_SDK_ROOT/cmdline-tools"
```

The Homebrew command-line-tools cask is stored outside that SDK root. Copy its `latest` directory only when the SDK does not already have command-line tools; this avoids a `Package path is not valid` error from the Homebrew wrapper without deleting an existing installation:

```bash
if [ -x "$ANDROID_SDK_ROOT/cmdline-tools/latest/bin/sdkmanager" ]; then
  echo "Using existing SDK command-line tools"
else
  cp -R "$(brew --prefix)/share/android-commandlinetools/cmdline-tools/latest" \
    "$ANDROID_SDK_ROOT/cmdline-tools/latest"
fi
```

Review the license prompts and accept the licenses you intend to use. Do not pipe an automatic answer into the prompt:

```bash
sdkmanager --sdk_root="$ANDROID_SDK_ROOT" --licenses
sdkmanager --sdk_root="$ANDROID_SDK_ROOT" \
  "platform-tools" "emulator" "platforms;android-34" \
  "system-images;android-34;google_apis;arm64-v8a"
```

## 3. Create or reuse `burner-test`

Reuse an existing AVD with this name. Only create it when it is not already listed; this command does not delete or overwrite an existing AVD:

```bash
if avdmanager list avd | awk -F': ' '$1 == "Name" { print $2 }' | grep -Fxq burner-test; then
  echo "Reusing existing burner-test AVD"
else
  echo no | avdmanager create avd \
    --name burner-test \
    --package "system-images;android-34;google_apis;arm64-v8a" \
    --device pixel_6
fi
```

Boot it headless from this shell (or start it in a second shell with the same SDK exports):

```bash
emulator -avd burner-test -port 5554 \
  -no-window -no-audio -no-snapshot-save -memory 3072
```

Wait for Android to finish booting, then verify both the serial and the AVD name. The helper checks the AVD immediately after `wait-for-device`, before any `shell` boot poll. A serial identifies an ADB port; it does not prove which AVD is behind that port:

```bash
scripts/wait_for_emulator_ready.sh burner-test emulator-5554
```

The expected Android version is `14` for the API 34 image. Never use an unqualified `adb shell` when a physical device may be attached.

## 4. Configure burner-phone

The core emulator path needs only PyYAML and Paramiko. Install those minimal dependencies in a repository-local virtual environment when you do not need the optional model stack:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install "PyYAML>=6.0" "paramiko>=3.0.0"
```

The full `requirements.txt` also includes `llama-cpp-python` and other model/runtime packages. A full install was not needed for this ADB-only path and is not claimed here.

Create a new config file without overwriting an existing one. Keep the emulator serial explicit:

```bash
CONFIG_PATH="$PWD/config.macos-emulator.yaml"
if [ -e "$CONFIG_PATH" ]; then
  echo "Using existing $CONFIG_PATH"
else
  cat > "$CONFIG_PATH" <<'YAML'
name: "burner-test"
device_type: "emulator"
adb_serial: "emulator-5554"
ip_address: null
adb_port: 5554
screen_pin: null
YAML
fi
```

Check the Python layer without touching a physical device:

```bash
.venv/bin/python -m unittest discover -s tests -v
```

Before `--list`, load the same explicit config path through the project's `load_config` using the workspace virtual environment. This refuses parse failures and any target other than exactly `(device_type, name, adb_serial) == ('emulator', 'burner-test', 'emulator-5554')`, before a `PhoneAgent` is constructed:

```bash
if ! .venv/bin/python scripts/verify_emulator_config.py "$CONFIG_PATH"; then
  exit 1
fi
if ! scripts/verify_emulator_target.sh burner-test emulator-5554; then
  exit 1
fi
.venv/bin/python phone_agent.py --config "$CONFIG_PATH" --list
```

## 5. Stop the emulator

Verify the target is still the intended AVD before shutting it down:

```bash
if ! scripts/verify_emulator_target.sh burner-test emulator-5554; then
  exit 1
fi
adb -s emulator-5554 emu kill
```

## Limitations found during verification

- On the verified API 34 headless run, Settings and Chrome displayed a `Process system isn't responding` dialog. Android 14 booted and ADB property/input/screenshot commands worked, but that dialog blocked clean UI verification.
- The project’s gaze, speech, vision, and TTS paths depend on Senter/Ollama services and are not part of this local ADB-only quickstart. Do not download a model or make a cloud call just to verify taps, text input, screenshots, app launch, or UI reads.
