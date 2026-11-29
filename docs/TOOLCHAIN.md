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
