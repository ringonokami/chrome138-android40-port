# Chrome 138 Port for Android 4.0+ (ICS / Jelly Bean / KitKat / Lollipop / Marshmallow)

Porting toolkit and compatibility shims to run **Google Chrome 138** (originally requiring Android 8.0 / API 26+) on **Android 4.0 Ice Cream Sandwich (API 14)** through **Android 6.0 Marshmallow (API 23)**, supporting both **ARMv7 (`armeabi-v7a`)** and **x86**.

> **Ported by:** [@_ringokami](https://x.com/_ringokami)

---

## Features & Compatibility Shims

- **Native C Shims (`build_shims_ics.py`)**:
  - `libaaudio.so`: AAudio / Android NDK API 21–26+ shim (AudioTrack / OpenSL ES fallback, `ASurfaceTexture`, `ATrace`, etc.)
  - `libmediandk.so`: MediaNDK (`AMediaCodec` / `AMediaFormat` / `AMediaCrypto`) compatibility layer
  - `libOpenKKES.so`: OpenGL ES / EGL compatibility layer
  - `libEG_.so`: EGL 1.4 wrapper that prevents GLES 3.0 `SIGSEGV` crashes on GLES 2.0-only Android 4.0–4.2 GPUs (e.g., Adreno 320) and handles surfaceless `eglMakeCurrent` via per-config 1×1 Pbuffers
  - ELF patching for Android 4.0–4.3 `linker` (`PT_GNU_RELRO` removal, pure-BSS `PT_LOAD` merging, H.264 hardware-decode priority over software VP9/AV1)
- **Java / Dalvik Compatibility Layer (`gen_icscompat.py`)**:
  - 240+ `j$.*` compatibility classes compiled against `android-15.jar` into **DEX 035** for Dalvik
  - `IcsMediaConfig` with built-in Settings toggles (`⋮` → Settings):
    - **HW Video Codec** toggle (API 16+)
    - **Lightweight 720p Rendering** toggle (for high-resolution devices such as 1080p/1200p tablets)
    - **Show Discover Feed** toggle (default ON; turn OFF to reduce New Tab Page memory usage)
  - Forces Phone UI (`ToolbarPhone`) on Android 4.x `sw600dp` tablets to prevent tab-strip scaling glitches
- **APK & Smali Patcher (`build_ics_apk.py`)**:
  - Repackages Chrome 138 (`minSdk=14`, co-installable package `com.androidics.chrome`)
  - Downgrades DEX headers to DEX 035 for Dalvik
  - Patches API 24–26+ calls (`Configuration.colorMode`, `GradientDrawable.getColor`, `HubLayout` instant tab switcher, `CompositorViewHolder` layout fix, etc.)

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

- **Google Account Sync (Chrome Sign-In)**: Native Chrome Sync requires Google Play Services signature verification matching Google's private signing key and `com.android.chrome` package name, so it cannot work in a re-signed port. **Web-based Google login** (`accounts.google.com`, YouTube, Gmail, Search) works normally.

---

## Disclaimer

This project is an independent technical/educational compatibility experiment and is not affiliated with Google LLC.
