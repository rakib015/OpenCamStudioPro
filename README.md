<p align="center">
  <img src="assets/logo.png" alt="OpenCam Studio Pro Logo" width="460"/>
</p>

# 🎥 OpenCam Studio Pro — Made by MOTAVAI

A **100% Offline, Private & Open-Source** studio webcam and microphone suite for Windows & Mobile. Turn any Android or iOS device into an ultra-low-latency 1080p/4K virtual webcam and microphone for Zoom, Discord, OBS, Google Meet, and Microsoft Teams—with **zero cloud servers, zero telemetry, and zero external data leaks**.

---

## 🔒 Privacy & Local-First Guarantee
- **100% Offline Local Processing**: Video, audio, AI background segmentation, and recordings never leave your local Wi-Fi or USB cable.
- **No Accounts, No Cloud, No Tracking**: Uses locally generated self-signed TLS certificates (`certs/`, gitignored) and local WebSocket/WebRTC peer connections.

---

## ✨ Key Features
- **3 Connection Modes**:
  1. **Browser QR / Wi-Fi Mode**: Scan the QR code with Chrome/Safari (supports adaptive-bitrate **WebSocket HD** & **WebRTC H.264/VP8**).
  2. **Zero-Latency USB Mode (ADB)**: Reverse-tethers `localhost:8088` over USB with zero SSL warnings and zero Wi-Fi stutter.
  3. **Native Android Companion Project** (`android_app/`): Auto-accepts local certificates and camera/mic permissions without browser chrome.
- **AI & Studio Suite**:
  - **AI Background Removal (No Green Screen)**: Offline MediaPipe Selfie Segmentation (`models/selfie_segmenter.tflite`) for Portrait Bokeh, Studio Slate, or Custom Virtual Backgrounds.
  - **Center Stage Face Tracking**: Smooth automatic pan & zoom following your face.
  - **Cinema 3D `.cube` LUT Color Grading** + Virtual Soft Ring Light + Green Screen Chroma Key with despill.
  - **Multi-Cam Scenes (`F1`–`F4`)**: Switch between Cam 1, Cam 2 (or PC webcam), Picture-in-Picture (PiP), and Split Screen.
  - **Two-Way Teleprompter**: Edit scripts on your PC and sync live scrolling to your phone lens.
- **Audio & Recording**:
  - 44.1 kHz PCM audio with Adaptive Noise Gate, Broadcast Peak Limiter, and 1-click **VB-Cable** routing.
  - Synced MP4 recording (`FFmpeg` audio+video muxing) and instant PNG snapshots.

---

## 🚀 Quick Start (Windows)

```bash
git clone https://github.com/<your-username>/OpenCamStudioPro.git
cd OpenCamStudioPro
pip install -r requirements.txt
python gui.py
```
Or simply double-click `run.bat`.

### Build Standalone Windows `.exe`
```bash
build_exe.bat
```
Outputs to `dist/OpenCamStudioPro/OpenCamStudioPro.exe`.

### Build Native Android App (`android_app/`)
Open `android_app/` in **Android Studio** (or run `./gradlew assembleDebug` with Android SDK 34 installed) to generate the `.apk`.

---

**Created by MOTAVAI**
