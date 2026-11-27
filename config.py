import json
import os

CONFIG_FILE = os.path.join(os.path.dirname(__file__), "settings.json")

DEFAULT_CONFIG = {
    "ip": "192.168.10.",
    "port": "4747",
    "resolution": "1920x1080 (1080p FHD)",
    "fps": "30 FPS (Standard)",
    "brightness": 0,
    "contrast": 10,
    "saturation": 10,
    "blur": 35,
    "zoom": 10,
    "flip_h": False,
    "flip_v": False,
    "rotation": 0,
    "filter": 0,
    "grid": 0,
    "auto_framing": False,
    "auto_wb": False,
    "audio_enabled": True,
    "audio_device_idx": 0,
    "audio_volume": 100,
    "limiter_enabled": True,
    "chroma_key": False,
    "chroma_bg_path": "",
    "chroma_tolerance": 40,
    "lower_third_enabled": False,
    "lower_third_name": "YOUR NAME",
    "lower_third_sub": "Presenter / Specialist",
    "lower_third_theme": 0,
    "studio_light_enabled": False,
    "studio_light_intensity": 40,
    "studio_light_temp": "warm",
    "watermark_enabled": False,
    "watermark_path": "",
    "watermark_position": 0,
    "watermark_opacity": 85,
    "watermark_scale": 15,
    "tally_overlay_enabled": True,
    "ai_bg_mode": 0,
    "ai_bg_path": "",
    "lut_preset": 0,
    "lut_path": "",
    "lut_intensity": 80,
    "scene_mode": "cam1",
    "start_minimized": False
}

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                cfg = DEFAULT_CONFIG.copy()
                cfg.update(data)
                return cfg
        except Exception:
            pass
    return DEFAULT_CONFIG.copy()

def save_config(cfg):
    try:
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(cfg, f, indent=2)
    except Exception as e:
        print(f"Error saving config: {e}")
