<p align="center">
  <img src="assets/logo.png" alt="OpenCam Studio Pro Logo" width="460"/>
</p>

<h1 align="center">OpenCam Studio Pro</h1>

<p align="center">
  <strong>100% Offline, Private Studio Webcam &amp; Microphone Suite for Windows &amp; Android/iOS</strong><br/>
  <em>Made by <strong>MOTAVAI</strong></em>
</p>

<p align="center">
  <a href="https://github.com/rakib015/OpenCamStudioPro/releases/tag/v1.0.0">
    <img src="https://img.shields.io/github/v/release/rakib015/OpenCamStudioPro?style=for-the-badge&color=00c6ff&label=Download" alt="Latest Release"/>
  </a>
  <a href="https://github.com/rakib015/OpenCamStudioPro/actions/workflows/build-android.yml">
    <img src="https://img.shields.io/github/actions/workflow/status/rakib015/OpenCamStudioPro/build-android.yml?style=for-the-badge&label=Android%20APK" alt="Android Build"/>
  </a>
  <img src="https://img.shields.io/badge/Privacy-100%25%20Offline-00ff88?style=for-the-badge" alt="100% Offline"/>
  <img src="https://img.shields.io/badge/Platform-Windows%20%7C%20Android%20%7C%20iOS-1f2533?style=for-the-badge" alt="Platforms"/>
  <a href="LICENSE">
    <img src="https://img.shields.io/badge/License-MIT-ffb300?style=for-the-badge" alt="MIT License"/>
  </a>
</p>

<p align="center">
  <a href="#-downloads">Downloads</a> •
  <a href="#-architecture">Architecture</a> •
  <a href="#-features">Features</a> •
  <a href="#-quick-start">Quick Start</a> •
  <a href="#%EF%B8%8F-hotkeys">Hotkeys</a> •
  <a href="#-troubleshooting">Troubleshooting</a>
</p>

---

Turn any **Android** or **iOS** phone into an ultra-low-latency **1080p / 2K / 4K** virtual webcam and broadcast microphone for **Zoom, Discord, OBS, Google Meet, and Microsoft Teams**—with **zero cloud servers, zero telemetry, and zero watermarks**.

---

## 📦 Downloads

Grab the latest ready-to-run binaries from [**GitHub Releases (v1.0.0)**](https://github.com/rakib015/OpenCamStudioPro/releases/tag/v1.0.0):

| Platform | Package | Notes |
| :--- | :--- | :--- |
| **Windows (x64)** | [`OpenCamStudioPro-Windows-x64.zip`](https://github.com/rakib015/OpenCamStudioPro/releases/download/v1.0.0/OpenCamStudioPro-Windows-x64.zip) | Extract and run `OpenCamStudioPro.exe` (no Python required) |
| **Android** | [`OpenCamMobile.apk`](https://github.com/rakib015/OpenCamStudioPro/releases/download/v1.0.0/OpenCamMobile.apk) | Native companion app — auto-accepts local TLS &amp; camera permissions |
| **iOS / Any Browser** | Built-in Web Broadcaster | Scan the QR code in the desktop app with Safari or Chrome |

---

## ✨ Features

| Category | Capabilities |
| :--- | :--- |
| **📡 Connections** | **Android APK**, **Browser QR (Wi-Fi)**, **Zero-Latency USB (ADB `localhost:8088`)**, &amp; **IP/DroidCam** scanner |
| **⚡ Streaming** | Adaptive-bitrate **WebSocket HD** &amp; **WebRTC (H.264/VP8)** at **30 / 60 FPS** up to **4K UHD** |
| **🧠 AI Studio** | **Green-Screen-Free AI Background Removal** (Portrait Bokeh, Custom Image, Studio Slate) + **Center Stage Face Tracking** |
| **🎨 Color &amp; FX** | **3D `.cube` LUT Color Grading**, **Virtual Soft Ring Light**, **Chroma Key + Green Despill**, **Lower-Third Banners**, &amp; **Logo Watermark** |
| **🎬 Multi-Cam** | **Cam 1**, **Cam 2** (2nd phone or PC webcam), **Picture-in-Picture (PiP)**, &amp; **Split Screen** |
| **📜 Teleprompter** | Edit scripts on your PC keyboard and sync live scrolling &amp; speed straight to your phone screen |
| **🎙️ Pro Audio** | 44.1 kHz PCM receiver with **Adaptive Noise Gate**, **Broadcast Peak Limiter**, &amp; 1-click **VB-Cable** routing |
| **⏺️ Capture** | Synced **MP4 recording** (`FFmpeg` audio+video muxing) &amp; instant **PNG snapshots** |

---

## 🔒 Privacy & Local-First Guarantee

- **100% Local Network Only**: Video, microphone audio, AI segmentation, and recordings never leave your Wi-Fi router or USB cable.
- **No Accounts or Tracking**: Uses locally generated self-signed TLS certificates (`certs/`, gitignored) and direct peer connections.
- See [SECURITY.md](SECURITY.md) for our privacy & security architecture.

---

## 🏗️ Architecture

```mermaid
flowchart LR
    Phone["📱 Phone (APK / Browser)"] -->|Wi-Fi HTTPS/WebRTC :8080| Server["🌐 MobileServer (aiohttp + aiortc)"]
    Phone -->|USB ADB :8088| Server
    Server -->|Latest-Frame Queue| Video["🎞️ VideoEngine (OpenCV + MediaPipe AI + 3D LUT)"]
    Server -->|44.1kHz PCM| Audio["🎙️ AudioEngine (Noise Gate + Limiter)"]
    Video --> Preview["🖥️ PySide6 Studio GUI"]
    Video --> VCam["📷 OBS Virtual Camera (Zoom / Discord / OBS)"]
    Audio --> VB["🔊 Speakers / VB-Cable Virtual Mic"]
    Video & Audio --> MP4["⏺️ FFmpeg Synced MP4 + Snapshots"]
```

<details>
<summary><strong>📁 Project Structure</strong></summary>

```text
OpenCamStudioPro/
├── gui.py                 # PySide6 Studio UI, hotkeys, system tray & action dock
├── video_engine.py        # Multi-cam compositing, MediaPipe AI segmentation, 3D LUTs & recording
├── audio_engine.py        # 44.1 kHz PCM receiver, noise gate, limiter & VB-Cable detection
├── server.py              # Dual HTTPS (:8080) / HTTP (:8088) server, WebSocket & WebRTC
├── mobile.html            # Adaptive-bitrate mobile web broadcaster & teleprompter
├── adb_helper.py          # 1-click ADB USB port & reverse forwarding
├── cert_gen.py            # Local self-signed TLS certificate generator
├── scanner.py             # Multi-threaded LAN camera discovery
├── config.py              # Persistent JSON settings
├── build_exe.bat          # Standalone Windows .exe builder (PyInstaller)
├── run.bat                # Windows launcher
├── assets/                # Brand logo & transparent app/EXE icons
├── models/                # Offline MediaPipe Selfie Segmentation & Haar Cascade models
└── android_app/           # Native Android companion app (Gradle / Java)
```
</details>

---

## 🚀 Quick Start

### Option A: Ready-to-Run Binaries
1. Download and extract [`OpenCamStudioPro-Windows-x64.zip`](https://github.com/rakib015/OpenCamStudioPro/releases/download/v1.0.0/OpenCamStudioPro-Windows-x64.zip), then open **`OpenCamStudioPro.exe`**.
2. Install [`OpenCamMobile.apk`](https://github.com/rakib015/OpenCamStudioPro/releases/download/v1.0.0/OpenCamMobile.apk) on Android *(or scan the QR code in Chrome/Safari)* and tap **START STREAM**.
3. Click **START VIRTUAL CAMERA** in the bottom dock and select **OBS Virtual Camera** in Zoom, Discord, Meet, or OBS.

### Option B: Run from Source (Python 3.12)
```bash
git clone https://github.com/rakib015/OpenCamStudioPro.git
cd OpenCamStudioPro
pip install -r requirements.txt
python gui.py
```
Or double-click `run.bat`. To build your own `.exe`, run `build_exe.bat`.

---

## ⌨️ Hotkeys

| Key | Action | Key | Action |
| :---: | :--- | :---: | :--- |
| **`F1`** | Switch to **Cam 1** | **`F5`** | Instant **PNG Snapshot** |
| **`F2`** | Switch to **Cam 2** | **`F6`** | Start / Stop **MP4 Recording** |
| **`F3`** | **Picture-in-Picture (PiP)** | **`F7`** | **Mute / Unmute** Mic |
| **`F4`** | **Split Screen** | **`F8`** | Start / Stop **Virtual Camera** |

---

## 🛠️ Troubleshooting

<details>
<summary><strong>Phone shows <code>ERR_TOO_MANY_RETRIES</code> or cannot reach PC</strong></summary>

- Turn **OFF** any active **VPN / AdGuard / 1.1.1.1 WARP** on your phone so local LAN (`192.168.x.x`) traffic isn't routed to the internet.
- Ensure your PC and phone are on the same Wi-Fi router and Windows Firewall allows TCP port `8080`.
- Or use **USB Cable Mode**: enable USB Debugging, click **Tether Zero-Install Browser via USB**, and open `http://localhost:8088` (bypasses VPNs and SSL warnings).
</details>

<details>
<summary><strong>Chrome shows <code>ERR_LOCAL_NETWORK_PERMISSION_MISSING</code></strong></summary>

- Tap **Continue ➔ Allow** on Chrome's *"Connect to nearby devices?"* prompt, or enable **Nearby devices** in **Phone Settings ➔ Apps ➔ Chrome ➔ Permissions**.
</details>

<details>
<summary><strong>Building the Android APK locally</strong></summary>

Open `android_app/` in **Android Studio** (SDK 34, JDK 17) or let the included [GitHub Actions workflow](.github/workflows/build-android.yml) build it automatically on push.
</details>

---

## 🤝 Contributing

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and [SECURITY.md](SECURITY.md) before opening a pull request.

<p align="center">
  <strong>Created by MOTAVAI</strong> • 100% Free, Offline &amp; Open Source
</p>
