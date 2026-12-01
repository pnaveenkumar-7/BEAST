# Native client toolchain bootstrap

This guide records the build environments required by the frozen client plan. Installation happens only with explicit approval. Nothing in this file authorises silent persistence, elevated services or distribution signing.

## Observed environment

At the start of P0 on the development workstation:

| Tool | Observed state |
| --- | --- |
| Node.js | `v26.12.1` available |
| npm | Available, but `npm.ps1` is blocked by PowerShell execution policy; invoke `npm.cmd` |
| Java | `21.0.12.1` LTS available |
| Rust / Cargo | Not installed; required for Tauri 2 |
| Android SDK / adb | Not installed; required for APK builds |
| Gradle | Not global; the Android Gradle wrapper will fetch the pinned version |

## Windows / Tauri prerequisites

1. Install the stable Rust toolchain through rustup from the official installer.
2. Ensure the Windows WebView2 runtime and Tauri 2 WebView2 development components are available.
3. Use `npm.cmd` for package operations if PowerShell script execution remains restricted:

   ```powershell
   npm.cmd --version
   ```

4. Verify:

   ```powershell
   node --version
   npm.cmd --version
   rustc --version
   cargo --version
   ```

## Android prerequisites

1. Install Android Studio or the Android command-line tools with a current SDK platform, build-tools and platform-tools.
2. Set `ANDROID_HOME` and `ANDROID_SDK_ROOT` to the SDK directory for the current user.
3. Accept all SDK licences before invoking Gradle.
4. Let the Gradle wrapper download the pinned Gradle distribution; do not hand-edit wrapper checksums.
5. Keep `local.properties`, signing keys, debug keystores and SDK paths local and ignored by Git.
6. Verify either an emulator image or a physical device with USB debugging, then:

   ```powershell
   adb version
   adb devices
   .\gradlew --version
   ```

## P4 verification results (2026-11-30)

### Windows / Tauri

| Check | Result |
| --- | --- |
| `rustup --version` | `1.29.3` installed through winget |
| `rustc --version` / `cargo --version` | `1.100.1` / `1.100.1`, stable MSVC host toolchain |
| `node --version` / `npm.cmd --version` | `v26.12.1` / `11.20.0` |
| WebView2 runtime | `158.0.4370.45` present |
| Real cargo compile | Passed: an ignored temporary hello-world binary compiled and ran successfully |

Visual Studio Build Tools with the VC Tools workload was installed after the user completed the elevation step. The initial probe had failed only on the missing `link.exe`; the same probe now compiles and runs. This verifies the Rust linker path but does not yet build a Tauri application, which remains a later client-build gate.

### Android

| Check | Result |
| --- | --- |
| SDK root | `%LOCALAPPDATA%\Android\Sdk`, exported to the current user as `ANDROID_HOME` and `ANDROID_SDK_ROOT` |
| Command-line tools | `23.0.0` (`sdkmanager --version` via Android CLI `1.1.16919734`) |
| Platform / build tools | `platforms/android-37.0`, `build-tools/37.0.0`, `platform-tools 37.0.3` |
| Licences | Accepted with `sdkmanager --licenses` |
| Emulator image | AVD `Medium_Phone_API_37.0`, Google APIs Play Store `x86_64`, based on Android 17.0; not booted during P4 |
| `adb version` / `adb devices` | `1.0.41`, platform-tools `37.0.3`; daemon started, no physical device attached |
| Gradle wrapper | `clients/android/gradlew.bat --version` succeeded with Gradle `9.9.3` and Java `21.0.12.1` |

The wrapper jar SHA-256 matches the checksum published with Gradle 9.9.3. `clients/android/local.properties`, `.gradle/`, `.kotlin/` and build directories stay local and ignored. An emulator image exists, but no device was attached or booted; APK end-to-end runs remain a P6 gate.

## P6 verification results (2026-12-01)

### Android toolchain

| Item | Value |
| --- | --- |
| Android Gradle Plugin | `9.5.3` with built-in Kotlin support |
| Compose compiler plugin | `2.4.21` |
| Compose BOM | `2026.11.01` |
| Gradle wrapper | `9.9.3` |
| Java / Kotlin toolchain | `21.0.12.1` / JVM target 21 |
| OkHttp | `5.5.1`, default certificate and hostname validation, redirects disabled |
| SDK levels | `compileSdk 37.0`, `minSdk 26`, `targetSdk 37` |
| Debug application ID | `com.beast.mobile.debug` |
| Emulator | AVD `Medium_Phone_API_37.0`, local backend through `adb reverse tcp:8000 tcp:8000` |

### Build and test results

| Check | Result |
| --- | --- |
| `:app:testDebugUnitTest` | Passed: 40 JVM tests |
| `:app:connectedDebugAndroidTest` | Passed: 5 instrumented Compose/session tests on `Medium_Phone_API_37.0` |
| `:app:assembleDebug` | Passed: unsigned debug APK at `clients/android/app/build/outputs/apk/debug/app-debug.apk` |
| Real local-API harness | Passed: 40 checks through `clients/android/scripts/e2e_local_api.py` |
| Manual R1 smoke | Sign-in, overview, chat/SSE, devices, approvals, cancel, emergency controls, alerts, diagnostics, sessions, audit and settings verified against the local development backend |

Bodyless server actions (task cancel/reject, device pause, logout) are sent as an empty JSON body because OkHttp rejects POST/PUT/PATCH without a request body. `OkHttpTransportTest` keeps that behaviour covered.

The debug APK is unsigned and intended only for local validation. It contains no provider key, VAPID private key, FCM server credential, device credential or production signing material.

## P7 verification results (2026-12-01)

### Windows / Tauri toolchain

| Item | Value |
| --- | --- |
| Tauri | `2.13.0` (crate and CLI) |
| Rust / Cargo | `1.100.1` |
| Node / npm | `26.12.1` / `11.20.0` |
| WebView2 runtime | `158.0.4370.45` |
| Frontend | React 19, TypeScript 5.9, Vite 7 |
| HTTP / SSE | Rust `reqwest` with TLS validation and redirects disabled; parsed frames emitted as `beast://sse` events |
| Token storage | Windows Credential Manager through `windows-sys` (`CredWriteW`/`CredReadW`), namespaced per server origin |
| Bundle identity | `BEAST Desktop` only; the device agent is never included |

### Build and test results

| Check | Result |
| --- | --- |
| `npm run typecheck` | Passed |
| `npm test` | Passed: 31 Vitest unit/component tests across 5 files |
| `npm run build` | Passed: Vite production webview bundle |
| `cargo test` | Passed: 8 Rust tests for URL policy, headers, SSE parsing and credential storage |
| `tauri build -- --debug --no-bundle` | Passed: unsigned debug EXE at `clients/windows/src-tauri/target/debug/beast-desktop.exe` |
| Launch smoke | Debug EXE starts and opens the `BEAST Desktop` window |
| Real local-API harness | Passed: 33 checks through `clients/windows/scripts/e2e_local_api.mjs` |
| Component coverage | Sign-in, overview, tasks/approval binding and emergency controls; SSE parsing, URL policy and credential scoping |

The E2E harness uses an isolated temporary SQLite database and resets only its own throwaway bootstrapped owner under `--bootstrap`. The running development server must point at the same `BEAST_DATABASE_URL`; do not run the harness against a production owner or database. Bodyless owner actions are sent as an explicit empty JSON object, matching the backend contract used by Android.

The debug EXE is unsigned and intended only for local validation. It contains no provider key, VAPID private key, FCM credential, device credential or code-signing material.

## Contract generation (P3)

From `backend`, regenerate the committed client contract and shared models after any API change:

```powershell
.\.venv\Scripts\beast-export-contract
```

This writes `contracts/openapi.json`, `contracts/client_routes.json`, the TypeScript interfaces and the Kotlin models. The Python contract-drift tests do not require Rust, Cargo, npm or the Android SDK; build verification remains a separate P4 gate.

## Isolation rules

- Android and Windows build environments are verified separately; a successful npm build is not evidence that an APK can be produced.
- No signing identity, keystore password, FCM service-account JSON or code-signing certificate is committed or echoed in logs.
- Initial builds are unsigned/debug artifacts. Production signing and distribution remain separate, explicitly approved phases.
- The Windows desktop build must not bundle, install or activate the device agent.
- The Android build must not contain provider keys, VAPID private keys, FCM server credentials or device credentials.
