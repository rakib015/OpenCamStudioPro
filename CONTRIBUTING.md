# Contributing to OpenCam Studio Pro

Thank you for contributing to **OpenCam Studio Pro** (by **MOTAVAI**)!

## Development Setup

1. Fork and clone the repository:
   ```bash
   git clone https://github.com/rakib015/OpenCamStudioPro.git
   cd OpenCamStudioPro
   ```
2. Install Python 3.12+ dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Run the desktop studio:
   ```bash
   python gui.py
   ```

## Guidelines

- **Privacy First**: Never add external telemetry, analytics, or cloud endpoints. All processing must remain 100% local.
- **Keep It Modular**:
  - Video processing & AI pipelines belong in `video_engine.py`.
  - Audio DSP & device routing belong in `audio_engine.py`.
  - Networking (WebSocket / WebRTC / HTTP) belongs in `server.py`.
  - Desktop UI belongs in `gui.py`.
- **Test Before Submitting**: Verify `python -c "import gui, video_engine, audio_engine, server"` passes without errors and test both Wi-Fi and USB streaming modes.

## Pull Requests

1. Create a feature branch (`git checkout -b feat/your-feature`).
2. Commit with clear, concise messages.
3. Open a Pull Request describing what changed and how it was verified.
