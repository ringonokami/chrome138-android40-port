# Chrome 138 Port for Android 4.0–7.1 (ICS / JB / KK / LP / MM / Nougat)

Porting toolkit and compatibility shims to run **Google Chrome 138** (originally requiring Android 8.0 / API 26+) on **Android 4.0 Ice Cream Sandwich (API 14)** through **Android 7.1 Nougat (API 25)**, supporting both **ARMv7 (`armeabi-v7a`)** and **x86**.

> **Ported by:** [@_ringokami](https://x.com/_ringokami)

---

## Features & Compatibility Shims

- **Native C Shims (`build_shims_ics.py`)**:
  - `libaaudio.so`: AAudio / Android NDK API 21–26+ shim (AudioTrack / OpenSL ES fallback, `ASurfaceTexture`, `ATrace`, `sigaction`-based `signal()`, etc.)
  - `libmediandk.so`: MediaNDK (`AMediaCodec` / `AMediaFormat` / `AMediaCrypto`) compatibility layer
  - `libOpenKKES.so`: OpenSL ES audio compatibility wrapper (float32-to-PCM16 conversion, real `SL_IID_*` pointer translation for Android 4.0–4.2 `libwilhelm.so`, soname-first `dlopen` for Android 7.0+ linker namespaces)
  - `libEG_.so`: EGL 1.4 wrapper that guards legacy GLES 2.0 GPUs (Adreno 200/220/225, Mali-400 MP2/MP4, PowerVR SGX) across Android 4.0–5.x+ (including `ro.opengles.version < 0x30000` devices), strips corrupting partial-update/damage/buffer-age/surfaceless EGL extensions, adds RGBA8888 → RGB565 `eglChooseConfig` fallback, prevents missing-`EGL_KHR_fence_sync` `SIGSEGV`, and handles surfaceless `eglMakeCurrent` via per-config 1×1 Pbuffers
  - ELF patching for Android 4.0–4.3 `linker` (`PT_GNU_RELRO` removal, pure-BSS `PT_LOAD` merging, H.264 hardware-decode priority over software VP9/AV1)
- **Java / Dalvik Compatibility Layer (`gen_icscompat.py`)**:
  - 240+ `j$.*` compatibility classes compiled against `android-15.jar` into **DEX 035** for Dalvik (including streaming 32 KB `MultiDexCompat` for low-RAM 768 MB–1 GB devices, hardware-VSync `Choreographer` delegation on API 16+, and `AudioTrack.getTimestamp()` playback-head fallback on API < 19)
  - Automatic low-RAM (`<= 1 GB` / `<= 768 MB`) and legacy GLES 2.0 GPU (`reqGlEsVersion < 0x30000`) profiling (`--enable-low-end-device-mode`, `--disable-gpu-rasterization`, `--disable-partial-raster`, `--disable-zero-copy`, safe GL extension allowlisting)
  - `IcsMediaConfig` with built-in Settings toggles (`⋮` → Settings):
    - **HW Video Codec** toggle (API 16+)
    - **VP9 / AV1 Video Codecs** toggle (default OFF on ARMv7 for H.264 hardware priority; dynamically restores VP9/AV1 in `libmonochrome.so` when enabled)
    - **Lightweight 720p Rendering** toggle (for high-resolution devices such as 1080p/1200p tablets)
    - **Show Discover Feed** toggle (default ON on 1 GB+ devices, default OFF on <= 768 MB devices to prevent NTP OOM; freely toggleable in Settings)
  - Forces Phone UI (`ToolbarPhone`) on Android 4.x `sw600dp` tablets to prevent tab-strip scaling glitches
- **APK & Smali Patcher (`build_ics_apk.py`)**:
  - Repackages Chrome 138 (`minSdk=14`, co-installable package `com.androidics.chrome`)
  - Disables `android:externalService` in binary `AndroidManifest.xml` and strips `BIND_EXTERNAL_SERVICE` for Android 7.0–7.1.2 (Nougat / LineageOS 14.1) compatibility
  - Downgrades DEX headers to DEX 035 for Dalvik
  - Patches API 16–26+ calls (`Configuration.colorMode`, `GradientDrawable.getColor`, `AppCompatSpinner` / `AnimatedVectorDrawable` download crashes, `AccessibilityNodeInfo`, `Clipboard`, `HubLayout` instant tab switcher, `CompositorViewHolder` layout fix, etc.)

---

## Repository Contents

> **Note:** Official Chrome APKs and proprietary Google binaries (`libmonochrome.so`, etc.) are **not** included in this repository. Supply your own Chrome 138 APK (`minAPI26`) to build.

| File | Description |
| --- | --- |
| `build_shims_ics.py` | Compiles ARMv7 / x86 native C shims (`libaaudio.so`, `libmediandk.so`, `libOpenKKES.so`, `libEG_.so`) via Android NDK |
| `gen_icscompat.py` | Generates and compiles the `j$.*` Java/Dalvik compatibility layer (`DEX 035`) |
| `build_ics_apk.py` | Patches smali/ELF, repackages, zipaligns, and signs the final `minSdk=14` APK |

---

## Known Limitations

- **Hardware CPU Requirement (`ARMv7 + VFPv3 + NEON` or `x86`)**: Official Chrome 138 `libmonochrome.so` is compiled for **ARMv7-A + VFPv3 + NEON** (or x86). Older **ARMv6** devices (e.g., Samsung Galaxy Y GT-S5360 with Broadcom BCM21553 / 290 MB RAM) and non-NEON ARMv7 devices (e.g., Tegra 2) cannot execute the native binary due to hardware instruction-set and RAM limits.
- **Google Account Sync (Chrome Sign-In)**: Native Chrome Sync requires Google Play Services signature verification matching Google's private signing key and `com.android.chrome` package name, so it cannot work in a re-signed port. **Web-based Google login** (`accounts.google.com`, YouTube, Gmail, Search) works normally.

---

## Disclaimer

This project is an independent technical/educational compatibility experiment and is not affiliated with Google LLC.
