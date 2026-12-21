# macOS + Android Emulator Quickstart

This path uses one local Android emulator named `burner-test`. It does not require Android Studio, a physical phone, or a cloud model.

## 1. Install the host tools

Homebrew is required. Install a JDK and the Android command-line tools:

```bash
brew install --cask temurin
brew install --cask android-commandlinetools
brew install android-platform-tools
```

If the Temurin cask cannot install because the macOS installer needs an interactive administrator password, use the user-managed Homebrew JDK instead:

```bash
brew install openjdk@17
export JAVA_HOME="$(brew --prefix openjdk@17)/libexec/openjdk.jdk/Contents/Home"
```

With the Temurin cask, set `JAVA_HOME` to the JDK 17 installation shown by `/usr/libexec/java_home -v 17`.

## 2. Put the SDK under the user home

Use one SDK root for every command in this guide:

```bash
export ANDROID_SDK_ROOT="$HOME/Library/Android/sdk"
export ANDROID_HOME="$ANDROID_SDK_ROOT"
export PATH="$JAVA_HOME/bin:$ANDROID_SDK_ROOT/cmdline-tools/latest/bin:$ANDROID_SDK_ROOT/platform-tools:$ANDROID_SDK_ROOT/emulator:$PATH"
mkdir -p "$ANDROID_SDK_ROOT/cmdline-tools"
```

The Homebrew command-line-tools cask is stored outside that SDK root. Copy its `latest` directory into the SDK before using `avdmanager`; this avoids a `Package path is not valid` error from the Homebrew wrapper:

```bash
rm -rf "$ANDROID_SDK_ROOT/cmdline-tools/latest"
cp -R "$(brew --prefix)/share/android-commandlinetools/cmdline-tools/latest" \
  "$ANDROID_SDK_ROOT/cmdline-tools/latest"
```

Accept the SDK licenses and install one ARM64 Google APIs image. API 34 is the verified choice in this campaign:

```bash
yes | sdkmanager --sdk_root="$ANDROID_SDK_ROOT" --licenses
sdkmanager --sdk_root="$ANDROID_SDK_ROOT" \
  "platform-tools" "emulator" "platforms;android-34" \
  "system-images;android-34;google_apis;arm64-v8a"
```

## 3. Create and boot `burner-test`

```bash
echo no | avdmanager create avd \
  --name burner-test \
  --package "system-images;android-34;google_apis;arm64-v8a" \
  --device pixel_6 \
  --force

emulator -avd burner-test -port 5554 \
  -no-window -no-audio -no-snapshot-save -memory 3072
```

Run the emulator in another terminal if you need to keep using the shell. Wait for Android to finish booting, then verify the serial explicitly:

```bash
adb devices -l
adb -s emulator-5554 wait-for-device
until [ "$(adb -s emulator-5554 shell getprop sys.boot_completed | tr -d '\r')" = 1 ]; do
  sleep 2
done
adb -s emulator-5554 shell getprop ro.build.version.release
```

The expected version is `14` for the API 34 image. Never use an unqualified `adb shell` when a physical device may be attached.

## 4. Configure burner-phone

From the repository root, create a virtual environment and install the project dependencies:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Copy `config.example.yaml` to a throwaway config path and keep the emulator serial explicit:

```yaml
name: "burner-test"
device_type: "emulator"
adb_serial: "emulator-5554"
ip_address: null
adb_port: 5554
screen_pin: null
```

Check the Python layer without touching a physical device:

```bash
.venv/bin/python phone_agent.py --config ./config.yaml --list
.venv/bin/python -m unittest discover -s tests -v
```

## 5. Stop the emulator

Verify the target first, then stop only the emulator:

```bash
adb devices -l
adb -s emulator-5554 emu kill
```

## Limitations found during verification

- The API 35 Google APIs ARM64 image booted, but `com.android.settings` failed with a `PermissionPolicyInternal` null-pointer error and the browser intent had no resolver. Use API 34 for this quickstart.
- The project’s gaze, speech, vision, and TTS paths depend on Senter/Ollama services and are not part of this local ADB-only quickstart. Do not download a model or make a cloud call just to verify taps, text input, screenshots, app launch, or UI reads.
