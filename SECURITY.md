# Security & Privacy Policy

## Local-First Architecture

**OpenCam Studio Pro** is designed from the ground up to keep all media and personal data **100% offline on your local network**:

- **Zero Cloud Servers**: Video frames, microphone audio, AI segmentation masks, and recordings are processed strictly on your device and PC.
- **Local TLS Certificates**: Self-signed certificates are generated on-demand in `certs/` (excluded via `.gitignore`) solely to satisfy browser `getUserMedia()` secure-context requirements over LAN.
- **No Telemetry**: The application does not collect usage metrics, crash reports, or analytics.

## Reporting a Vulnerability

If you discover a security issue, please open a private security advisory on GitHub or contact the maintainer (**MOTAVAI**) before public disclosure.
