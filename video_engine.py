import cv2
import numpy as np
import time
import threading
import os
import pyvirtualcam
from pyvirtualcam import PixelFormat

class VideoEngine:
    def __init__(self, status_callback=None):
        self.status_callback = status_callback
        
        # Stream capture state
        self.cap = None
        self.is_capturing = False
        self.current_source = None
        self.source_type = "none"
        
        # Latest raw frame from source (BGR) + Multi-Cam PiP slots
        self.latest_raw_frame = None
        self.cam_frames = {"cam1": None, "cam2": None}
        self.scene_mode = "cam1" # "cam1", "cam2", "pip", "split"
        self.raw_frame_lock = threading.Lock()
        self.local_cam2_cap = None
        self.local_cam2_thread = None
        self.local_cam2_running = False

        # Non-blocking latest-frame JPEG decoder (prevents asyncio loop blocking & frame queue lag)
        self._pending_jpegs = {}
        self._jpeg_lock = threading.Lock()
        self._jpeg_event = threading.Event()
        self._decoder_thread = threading.Thread(target=self._ws_decode_worker, daemon=True)
        self._decoder_thread.start()
        
        # Threading
        self.capture_thread = None
        self.virtualcam_thread = None
        self.stop_signal = threading.Event()
        
        # Virtual Camera state
        self.vcam = None
        self.vcam_active = False
        self.vcam_backend = "obs" # "obs" or "unitycapture"
        self.target_width = 1920
        self.target_height = 1080
        self.target_fps = 30
        
        # Adjustments
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.flip_h = False
        self.flip_v = False
        self.rotation = 0
        self.brightness = 0
        self.contrast = 1.0
        self.saturation = 1.0
        
        # Framing Grids: "none", "rule_of_thirds", "crosshair", "safe_zone"
        self.active_grid = "none"
        
        # Auto White Balance
        self.auto_white_balance = False
        
        # AI Auto-Framing (Apple Center Stage)
        self.auto_framing = False
        self.smooth_pan_x = 0.0
        self.smooth_pan_y = 0.0
        self.smooth_zoom = 1.0
        
        # Lower-Third Studio Banner
        self.lower_third_enabled = False
        self.lower_third_title = "YOUR NAME"
        self.lower_third_subtitle = "Presenter / Host"
        self.lower_third_theme = "cyber_cyan" # "cyber_cyan", "studio_gold", "crimson", "minimal_dark"
        
        # Chroma Key (Green Screen Replacement)
        self.chroma_key_enabled = False
        self.chroma_bg_image = None
        self.chroma_color_target = "green" # "green" or "blue"
        self.chroma_tolerance = 40

        # Custom Channel Watermark / Logo
        self.watermark_enabled = False
        self.watermark_path = None
        self.watermark_image = None
        self.watermark_position = "top_right" # "top_right", "top_left", "bottom_right", "bottom_left"
        self.watermark_opacity = 0.85
        self.watermark_scale = 0.15 # 15% of frame width

        # Virtual Soft Ring Light / Portrait Fill Lighting
        self.studio_light_enabled = False
        self.studio_light_intensity = 40 # 0 to 100
        self.studio_light_temp = "warm" # "warm", "daylight", "cool"

        # Broadcast On-Air Tally Overlay
        self.tally_overlay_enabled = True

        # AI Person Segmentation (Green-Screen-Free Background Removal)
        self.ai_bg_mode = "none" # "none", "blur", "image", "slate"
        self.ai_bg_image = None
        self._prev_person_mask = None
        self.segmenter = None
        self.seg_lock = threading.Lock()
        try:
            import mediapipe as mp
            from mediapipe.tasks import python as mp_python
            from mediapipe.tasks.python import vision as mp_vision
            seg_model = os.path.join(os.path.dirname(__file__), "models", "selfie_segmenter.tflite")
            if os.path.isfile(seg_model):
                base_opts = mp_python.BaseOptions(model_asset_path=seg_model)
                seg_opts = mp_vision.ImageSegmenterOptions(base_options=base_opts, output_confidence_masks=True)
                self.segmenter = mp_vision.ImageSegmenter.create_from_options(seg_opts)
                self._mp_image_cls = mp.Image
                self._mp_image_fmt = mp.ImageFormat.SRGB
        except Exception as e:
            print(f"AI Segmenter notice: {e}")

        # Cinema 3D .cube LUT Color Grading
        self.lut_preset = "none" # "none", "teal_orange", "kodak_warm", "matte_cinema", "custom"
        self.lut_path = None
        self.lut_table = None
        self.lut_intensity = 0.80
        
        # Recording state
        self.is_recording = False
        self.recorder = None
        self.record_filename = None
        self.record_start_time = 0
        self.record_frames = 0
        self.record_lock = threading.Lock()
        
        # Filters: "none", "blur_bg", "beauty", "sharp", "grayscale", "warm", "cool"
        self.active_filter = "none"
        self.blur_intensity = 35 # 15 to 65
        
        # Face cascade for bokeh blur & auto framing
        self.face_cascade = None
        cascade_candidates = [
            os.path.join(os.path.dirname(__file__), "models", "haarcascade_frontalface_default.xml"),
            os.path.join(getattr(cv2.data, "haarcascades", ""), "haarcascade_frontalface_default.xml")
        ]
        for cp in cascade_candidates:
            if os.path.isfile(cp):
                try:
                    casc = cv2.CascadeClassifier(cp)
                    if not casc.empty():
                        self.face_cascade = casc
                        break
                except Exception:
                    pass
            
        # Stats
        self.fps_in = 0.0
        self.total_frames = 0
        self.last_frame_time = time.time()
        
    def set_adjustments(self, zoom=None, flip_h=None, flip_v=None, rotation=None, 
                        brightness=None, contrast=None, saturation=None, active_filter=None,
                        active_grid=None, auto_white_balance=None, auto_framing=None,
                        lower_third_enabled=None, lower_third_title=None, lower_third_subtitle=None, lower_third_theme=None,
                        chroma_key_enabled=None, chroma_bg_image=None, chroma_tolerance=None, blur_intensity=None,
                        watermark_enabled=None, watermark_path=None, watermark_position=None, watermark_opacity=None, watermark_scale=None,
                        studio_light_enabled=None, studio_light_intensity=None, studio_light_temp=None, tally_overlay_enabled=None,
                        ai_bg_mode=None, ai_bg_image=None, lut_preset=None, lut_path=None, lut_intensity=None, scene_mode=None):
        if zoom is not None: self.zoom = max(1.0, min(5.0, zoom))
        if flip_h is not None: self.flip_h = flip_h
        if flip_v is not None: self.flip_v = flip_v
        if rotation is not None: self.rotation = rotation
        if brightness is not None: self.brightness = brightness
        if contrast is not None: self.contrast = contrast
        if saturation is not None: self.saturation = saturation
        if active_filter is not None: self.active_filter = active_filter
        if active_grid is not None: self.active_grid = active_grid
        if auto_white_balance is not None: self.auto_white_balance = auto_white_balance
        if auto_framing is not None: self.auto_framing = auto_framing
        if lower_third_enabled is not None: self.lower_third_enabled = lower_third_enabled
        if lower_third_title is not None: self.lower_third_title = lower_third_title
        if lower_third_subtitle is not None: self.lower_third_subtitle = lower_third_subtitle
        if lower_third_theme is not None: self.lower_third_theme = lower_third_theme
        if chroma_key_enabled is not None: self.chroma_key_enabled = chroma_key_enabled
        if chroma_bg_image is not None: self.chroma_bg_image = chroma_bg_image
        if chroma_tolerance is not None: self.chroma_tolerance = max(15, min(90, chroma_tolerance))
        if blur_intensity is not None: self.blur_intensity = max(15, min(65, blur_intensity | 1))
        if watermark_enabled is not None: self.watermark_enabled = watermark_enabled
        if watermark_path is not None:
            if watermark_path != self.watermark_path:
                self.watermark_path = watermark_path
                if watermark_path and os.path.isfile(watermark_path):
                    self.watermark_image = cv2.imread(watermark_path, cv2.IMREAD_UNCHANGED)
                else:
                    self.watermark_image = None
        if watermark_position is not None: self.watermark_position = watermark_position
        if watermark_opacity is not None: self.watermark_opacity = max(0.05, min(1.0, watermark_opacity))
        if watermark_scale is not None: self.watermark_scale = max(0.05, min(0.40, watermark_scale))
        if studio_light_enabled is not None: self.studio_light_enabled = studio_light_enabled
        if studio_light_intensity is not None: self.studio_light_intensity = max(0, min(100, studio_light_intensity))
        if studio_light_temp is not None: self.studio_light_temp = studio_light_temp
        if tally_overlay_enabled is not None: self.tally_overlay_enabled = tally_overlay_enabled
        if ai_bg_mode is not None: self.ai_bg_mode = ai_bg_mode
        if ai_bg_image is not None: self.ai_bg_image = ai_bg_image
        if scene_mode is not None: self.scene_mode = scene_mode
        if lut_intensity is not None: self.lut_intensity = max(0.0, min(1.0, lut_intensity))
        if lut_preset is not None or lut_path is not None:
            if lut_preset is not None:
                self.lut_preset = lut_preset
            if lut_path is not None and lut_path != self.lut_path:
                self.lut_path = lut_path
            if self.lut_preset == "custom" and self.lut_path and os.path.isfile(self.lut_path):
                self.lut_table = self._load_cube_lut(self.lut_path)
            elif self.lut_preset in ("teal_orange", "kodak_warm", "matte_cinema"):
                self.lut_table = self._build_preset_lut(self.lut_preset)
            else:
                self.lut_table = None

    def start_url_capture(self, url):
        self.stop_capture()
        self.source_type = "url"
        self.current_source = url
        self.stop_signal.clear()
        self.capture_thread = threading.Thread(target=self._capture_worker_url, daemon=True)
        self.capture_thread.start()

    def start_websocket_feed(self):
        self.stop_capture()
        self.source_type = "websocket"
        self.stop_signal.clear()
        self.is_capturing = True

    def push_websocket_frame(self, jpeg_bytes, cam_id="cam1"):
        if self.source_type != "websocket":
            return
        if len(jpeg_bytes) > 2 and jpeg_bytes[0] == 0x01:
            jpeg_bytes = jpeg_bytes[1:]
        # Keep only the newest undecoded packet per camera to eliminate Wi-Fi queue lag
        with self._jpeg_lock:
            self._pending_jpegs[cam_id] = jpeg_bytes
        self._jpeg_event.set()

    def _ws_decode_worker(self):
        while True:
            self._jpeg_event.wait(timeout=0.5)
            self._jpeg_event.clear()
            with self._jpeg_lock:
                items = list(self._pending_jpegs.items())
                self._pending_jpegs.clear()
            for cam_id, jpeg_bytes in items:
                try:
                    nparr = np.frombuffer(jpeg_bytes, np.uint8)
                    frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
                    if frame is not None:
                        self.push_raw_frame(frame, cam_id=cam_id)
                except Exception:
                    pass

    def push_raw_frame(self, frame, cam_id="cam1"):
        """Accepts a decoded BGR numpy frame (from WebRTC or WebSocket) for the specified camera slot."""
        if frame is None:
            return
        with self.raw_frame_lock:
            self.cam_frames[cam_id] = frame
            if cam_id == "cam1":
                self.latest_raw_frame = frame
        if cam_id == "cam1":
            self._update_fps_in()

    def clear_frame(self, cam_id=None):
        with self.raw_frame_lock:
            if cam_id:
                self.cam_frames[cam_id] = None
                if cam_id == "cam1":
                    self.latest_raw_frame = None
            else:
                self.latest_raw_frame = None
                self.cam_frames["cam1"] = None
                self.cam_frames["cam2"] = None
        if cam_id in (None, "cam1"):
            self.fps_in = 0.0

    def start_local_cam2(self, device_idx=0):
        """Captures a local PC webcam or capture card into Cam 2 for PiP / Split-Screen scenes."""
        self.stop_local_cam2()
        self.local_cam2_cap = cv2.VideoCapture(device_idx)
        if not self.local_cam2_cap.isOpened():
            self.local_cam2_cap = None
            return False
        self.local_cam2_running = True
        self.local_cam2_thread = threading.Thread(target=self._local_cam2_worker, daemon=True)
        self.local_cam2_thread.start()
        return True

    def stop_local_cam2(self):
        self.local_cam2_running = False
        if self.local_cam2_thread and self.local_cam2_thread.is_alive():
            self.local_cam2_thread.join(timeout=1.0)
        if self.local_cam2_cap:
            try:
                self.local_cam2_cap.release()
            except Exception:
                pass
            self.local_cam2_cap = None
        with self.raw_frame_lock:
            self.cam_frames["cam2"] = None

    def _local_cam2_worker(self):
        while self.local_cam2_running and self.local_cam2_cap:
            ret, frame = self.local_cam2_cap.read()
            if ret and frame is not None:
                with self.raw_frame_lock:
                    self.cam_frames["cam2"] = frame
            else:
                time.sleep(0.02)

    def stop_capture(self):
        self.stop_signal.set()
        self.is_capturing = False
        if self.capture_thread and self.capture_thread.is_alive():
            self.capture_thread.join(timeout=1.0)
        if self.cap:
            try:
                self.cap.release()
            except Exception:
                pass
            self.cap = None
        with self.raw_frame_lock:
            self.latest_raw_frame = None

    def _update_fps_in(self):
        now = time.time()
        dt = now - self.last_frame_time
        if dt > 0:
            current_instant_fps = 1.0 / dt
            self.fps_in = 0.9 * self.fps_in + 0.1 * current_instant_fps
        self.last_frame_time = now
        self.total_frames += 1

    def _capture_worker_url(self):
        url = self.current_source
        self.cap = cv2.VideoCapture(url)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        
        self.is_capturing = self.cap.isOpened()
        if self.status_callback:
            self.status_callback("connected" if self.is_capturing else "failed")
            
        consecutive_failures = 0
        while not self.stop_signal.is_set():
            if not self.cap or not self.cap.isOpened():
                time.sleep(0.5)
                continue
                
            ret, frame = self.cap.read()
            if ret and frame is not None:
                consecutive_failures = 0
                with self.raw_frame_lock:
                    self.latest_raw_frame = frame
                self._update_fps_in()
            else:
                consecutive_failures += 1
                if consecutive_failures > 50:
                    time.sleep(0.5)
                else:
                    time.sleep(0.01)
                    
        self.is_capturing = False
        if self.cap:
            self.cap.release()
            self.cap = None

    def process_frame(self, frame, for_preview=False):
        if frame is None:
            return None

        # Downscale oversized frames BEFORE heavy filters when rendering GUI preview
        if for_preview and (self.active_filter in ("beauty", "blur_bg") or self.ai_bg_mode != "none"):
            ph, pw = frame.shape[:2]
            max_dim = max(ph, pw)
            if max_dim > 1280:
                scale = 1280.0 / max_dim
                frame = cv2.resize(frame, (int(pw * scale), int(ph * scale)), interpolation=cv2.INTER_AREA)

        h, w = frame.shape[:2]

        # 1. AI Auto-Framing (Apple Center Stage)
        if self.auto_framing and self.face_cascade is not None:
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            small = cv2.resize(gray, (0, 0), fx=0.5, fy=0.5)
            faces = self.face_cascade.detectMultiScale(small, scaleFactor=1.2, minNeighbors=4, minSize=(30, 30))
            if len(faces) > 0:
                fx, fy, fw, fh = faces[0]
                face_cx = (fx * 2 + fw) / w - 0.5
                face_cy = (fy * 2 + fh) / h - 0.5
                
                target_pan_x = np.clip(face_cx * 2.0, -1.0, 1.0)
                target_pan_y = np.clip(face_cy * 2.0, -1.0, 1.0)
                
                self.smooth_pan_x = 0.92 * self.smooth_pan_x + 0.08 * target_pan_x
                self.smooth_pan_y = 0.92 * self.smooth_pan_y + 0.08 * target_pan_y
                self.smooth_zoom = 0.94 * self.smooth_zoom + 0.06 * 1.35
            else:
                self.smooth_pan_x = 0.95 * self.smooth_pan_x
                self.smooth_pan_y = 0.95 * self.smooth_pan_y
                self.smooth_zoom = 0.95 * self.smooth_zoom + 0.05 * 1.0
                
            eff_zoom = self.smooth_zoom * self.zoom
            eff_pan_x = self.smooth_pan_x
            eff_pan_y = self.smooth_pan_y
        else:
            eff_zoom = self.zoom
            eff_pan_x = self.pan_x
            eff_pan_y = self.pan_y
        
        # 2. Digital Zoom & Pan
        if eff_zoom > 1.0:
            new_w = int(w / eff_zoom)
            new_h = int(h / eff_zoom)
            center_x = int(w / 2 + eff_pan_x * (w - new_w) / 2)
            center_y = int(h / 2 + eff_pan_y * (h - new_h) / 2)
            x1 = max(0, min(w - new_w, center_x - new_w // 2))
            y1 = max(0, min(h - new_h, center_y - new_h // 2))
            frame = frame[y1:y1 + new_h, x1:x1 + new_w]

        # 3. Rotation
        if self.rotation == 90:
            frame = cv2.rotate(frame, cv2.ROTATE_90_CLOCKWISE)
        elif self.rotation == 180:
            frame = cv2.rotate(frame, cv2.ROTATE_180)
        elif self.rotation == 270:
            frame = cv2.rotate(frame, cv2.ROTATE_90_COUNTERCLOCKWISE)

        # 4. Flips (Mirroring)
        if self.flip_h and self.flip_v:
            frame = cv2.flip(frame, -1)
        elif self.flip_h:
            frame = cv2.flip(frame, 1)
        elif self.flip_v:
            frame = cv2.flip(frame, 0)

        # 5. Chroma Key (Green Screen Replacement)
        if self.chroma_key_enabled:
            frame = self._apply_chroma_key(frame)

        # 6. Auto White Balance (Gray World algorithm)
        if self.auto_white_balance:
            b, g, r = cv2.split(frame)
            b_avg, g_avg, r_avg = np.mean(b), np.mean(g), np.mean(r)
            k = (b_avg + g_avg + r_avg) / 3.0
            if b_avg > 0 and g_avg > 0 and r_avg > 0:
                b = np.clip(b * (k / b_avg), 0, 255).astype(np.uint8)
                g = np.clip(g * (k / g_avg), 0, 255).astype(np.uint8)
                r = np.clip(r * (k / r_avg), 0, 255).astype(np.uint8)
                frame = cv2.merge([b, g, r])

        # 7. Color Adjustments
        if self.brightness != 0 or self.contrast != 1.0 or self.saturation != 1.0:
            if self.contrast != 1.0 or self.brightness != 0:
                frame = cv2.convertScaleAbs(frame, alpha=self.contrast, beta=self.brightness)
                
            if self.saturation != 1.0:
                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV).astype(np.float32)
                hsv[:, :, 1] = np.clip(hsv[:, :, 1] * self.saturation, 0, 255)
                frame = cv2.cvtColor(hsv.astype(np.uint8), cv2.COLOR_HSV2BGR)

        # 8. Visual Filters & AI Virtual Background
        if self.ai_bg_mode != "none":
            frame = self._apply_ai_background(frame)

        if self.active_filter == "blur_bg":
            frame = self._apply_bokeh_blur(frame)
        elif self.active_filter == "beauty":
            # Fast half-res bilateral filter blended with original to keep eyes/hair crisp
            small_b = cv2.resize(frame, (0, 0), fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
            smooth_b = cv2.bilateralFilter(small_b, d=7, sigmaColor=55, sigmaSpace=55)
            smooth_up = cv2.resize(smooth_b, (w, h), interpolation=cv2.INTER_LINEAR)
            frame = cv2.addWeighted(smooth_up, 0.65, frame, 0.35, 0)
        elif self.active_filter == "sharp":
            gaussian = cv2.GaussianBlur(frame, (0, 0), 2.0)
            frame = cv2.addWeighted(frame, 1.5, gaussian, -0.5, 0)
        elif self.active_filter == "grayscale":
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            frame = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        elif self.active_filter == "warm":
            b, g, r = cv2.split(frame)
            r = np.clip(r * 1.15, 0, 255).astype(np.uint8)
            b = np.clip(b * 0.88, 0, 255).astype(np.uint8)
            frame = cv2.merge([b, g, r])
        elif self.active_filter == "cool":
            b, g, r = cv2.split(frame)
            b = np.clip(b * 1.15, 0, 255).astype(np.uint8)
            r = cv2.clip(r * 0.88, 0, 255).astype(np.uint8) if hasattr(cv2, 'clip') else np.clip(r * 0.88, 0, 255).astype(np.uint8)
            frame = cv2.merge([b, g, r])

        # 8b. Cinema 3D LUT Color Grading
        if self.lut_table is not None and self.lut_intensity > 0:
            frame = self._apply_lut(frame)

        # 9. Virtual Soft Ring Light / Face Fill Illumination
        if self.studio_light_enabled and self.studio_light_intensity > 0:
            frame = self._apply_studio_light(frame)

        # 10. Lower Third Banner
        if self.lower_third_enabled:
            frame = self._apply_lower_third(frame)

        # 11. Custom Logo / Watermark Overlay
        if self.watermark_enabled and self.watermark_image is not None:
            frame = self._apply_watermark(frame)

        # Write to recorder
        if self.is_recording and not for_preview:
            with self.record_lock:
                if self.recorder:
                    try:
                        rec_frame = cv2.resize(frame, (self.target_width, self.target_height))
                        self.recorder.write(rec_frame)
                        self.record_frames += 1
                    except Exception:
                        pass

        # 12. Broadcast On-Air Tally HUD (preview or stream)
        if self.tally_overlay_enabled and (self.is_recording or self.vcam_active):
            frame = self._apply_tally_light(frame)

        # 13. Composition Grid (preview only)
        if for_preview and self.active_grid != "none":
            frame = self._apply_grid_overlay(frame)

        return frame

    def _despill_green(self, frame):
        """Broadcast-grade green spill suppressor to eliminate green halo around hair/shoulders."""
        b, g, r = cv2.split(frame.astype(np.float32))
        max_rb = np.maximum(r, b)
        excess = np.maximum(0.0, g - max_rb)
        g = g - excess * 0.85
        despilled = cv2.merge([b, g, r])
        return np.clip(despilled, 0, 255).astype(np.uint8)

    def _apply_chroma_key(self, frame):
        h, w = frame.shape[:2]
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
        
        # Target green with adjustable tolerance
        tol = self.chroma_tolerance
        lower_green = np.array([max(25, 50 - tol // 2), 40, 40])
        upper_green = np.array([min(95, 70 + tol // 2), 255, 255])
        mask = cv2.inRange(hsv, lower_green, upper_green)
        
        # Feather mask
        mask = cv2.GaussianBlur(mask, (7, 7), 0)
        alpha = (mask.astype(np.float32) / 255.0)[:, :, np.newaxis]
        
        if self.chroma_bg_image is not None and os.path.isfile(self.chroma_bg_image):
            bg = cv2.imread(self.chroma_bg_image)
            bg = cv2.resize(bg, (w, h))
        else:
            # Default elegant modern office blurred background
            bg = np.zeros((h, w, 3), dtype=np.uint8)
            bg[:, :] = (30, 25, 20) # Deep charcoal slate
            
        despilled_fg = self._despill_green(frame)
        result = (despilled_fg * (1.0 - alpha) + bg * alpha).astype(np.uint8)
        return result

    def _apply_lower_third(self, frame):
        h, w = frame.shape[:2]
        overlay = frame.copy()
        
        # Lower third dimensions
        lt_w = int(w * 0.45)
        lt_h = int(h * 0.12)
        x1 = int(w * 0.05)
        y1 = int(h * 0.82)
        x2 = x1 + lt_w
        y2 = y1 + lt_h
        
        # Theme colors (BGR)
        themes = {
            "cyber_cyan": ((0, 242, 254), (18, 22, 30)),
            "studio_gold": ((50, 180, 255), (20, 20, 20)),
            "crimson": ((87, 71, 255), (25, 15, 15)),
            "minimal_dark": ((180, 180, 180), (10, 12, 16))
        }
        accent_color, bg_color = themes.get(self.lower_third_theme, themes["cyber_cyan"])
        
        # Background ribbon with rounded aesthetic
        cv2.rectangle(overlay, (x1, y1), (x2, y2), bg_color, -1)
        # Accent left glowing vertical line
        cv2.rectangle(overlay, (x1, y1), (x1 + 6, y2), accent_color, -1)
        
        # Blend ribbon
        frame = cv2.addWeighted(overlay, 0.82, frame, 0.18, 0)
        
        # Draw texts
        font = cv2.FONT_HERSHEY_DUPLEX
        font_scale_title = max(0.5, lt_h * 0.009)
        font_scale_sub = max(0.4, lt_h * 0.006)
        
        cv2.putText(frame, self.lower_third_title, (x1 + 18, y1 + int(lt_h * 0.52)), 
                    font, font_scale_title, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(frame, self.lower_third_subtitle, (x1 + 18, y1 + int(lt_h * 0.85)), 
                    font, font_scale_sub, accent_color, 1, cv2.LINE_AA)
        return frame

    def _apply_grid_overlay(self, frame):
        h, w = frame.shape[:2]
        color = (0, 242, 254)
        alpha = 0.5
        overlay = frame.copy()

        if self.active_grid == "rule_of_thirds":
            cv2.line(overlay, (w // 3, 0), (w // 3, h), color, 1)
            cv2.line(overlay, (2 * w // 3, 0), (2 * w // 3, h), color, 1)
            cv2.line(overlay, (0, h // 3), (w, h // 3), color, 1)
            cv2.line(overlay, (0, 2 * h // 3), (w, 2 * h // 3), color, 1)
        elif self.active_grid == "crosshair":
            cv2.line(overlay, (w // 2, 0), (w // 2, h), color, 1)
            cv2.line(overlay, (0, h // 2), (w, h // 2), color, 1)
            cv2.circle(overlay, (w // 2, h // 2), 40, color, 1)
        elif self.active_grid == "safe_zone":
            margin_x = int(w * 0.1)
            margin_y = int(h * 0.1)
            cv2.rectangle(overlay, (margin_x, margin_y), (w - margin_x, h - margin_y), color, 1)

        return cv2.addWeighted(overlay, alpha, frame, 1 - alpha, 0)

    def _apply_studio_light(self, frame):
        """Simulates soft studio ring-light illumination, filling shadows and enhancing facial tones."""
        h, w = frame.shape[:2]
        intensity = (self.studio_light_intensity / 100.0) * 0.35 # subtle max 35% boost

        # Center coordinates for portrait lighting
        cx = w // 2
        cy = int(h * 0.42)
        if self.auto_framing and hasattr(self, 'smooth_pan_x'):
            cx = int(w / 2 + self.smooth_pan_x * (w * 0.2))
            cy = int(h * 0.42 + self.smooth_pan_y * (h * 0.2))

        # Radial soft falloff mask
        y, x = np.ogrid[:h, :w]
        dist_sq = ((x - cx) / (w * 0.65)) ** 2 + ((y - cy) / (h * 0.65)) ** 2
        light_mask = np.clip(1.0 - dist_sq, 0.0, 1.0).astype(np.float32)
        light_mask = cv2.GaussianBlur(light_mask, (51, 51), 0)

        # Tone tinting (BGR)
        if self.studio_light_temp == "warm":
            color_weights = np.array([0.85, 1.05, 1.25], dtype=np.float32) # warm amber/gold
        elif self.studio_light_temp == "cool":
            color_weights = np.array([1.25, 1.05, 0.90], dtype=np.float32) # cool studio white
        else:
            color_weights = np.array([1.05, 1.05, 1.05], dtype=np.float32) # daylight 5000K

        # Apply soft additive fill
        boost = (light_mask[:, :, np.newaxis] * intensity * color_weights * 255.0).astype(np.float32)
        lit_frame = np.clip(frame.astype(np.float32) + boost, 0, 255).astype(np.uint8)
        return lit_frame

    def _apply_watermark(self, frame):
        """Overlays custom brand logo/watermark with transparency in user-selected corner."""
        if self.watermark_image is None:
            return frame

        h, w = frame.shape[:2]
        wm = self.watermark_image
        target_wm_w = max(40, int(w * self.watermark_scale))
        aspect = wm.shape[0] / wm.shape[1]
        target_wm_h = max(20, int(target_wm_w * aspect))

        wm_resized = cv2.resize(wm, (target_wm_w, target_wm_h), interpolation=cv2.INTER_AREA)

        # Coordinates with 24px padding
        pad_x, pad_y = 24, 24
        if self.watermark_position == "top_left":
            x1, y1 = pad_x, pad_y
        elif self.watermark_position == "bottom_left":
            x1, y1 = pad_x, h - target_wm_h - pad_y
        elif self.watermark_position == "bottom_right":
            x1, y1 = w - target_wm_w - pad_x, h - target_wm_h - pad_y
        else: # top_right
            x1, y1 = w - target_wm_w - pad_x, pad_y

        x2, y2 = x1 + target_wm_w, y1 + target_wm_h
        if x1 < 0 or y1 < 0 or x2 > w or y2 > h:
            return frame

        roi = frame[y1:y2, x1:x2]
        if wm_resized.shape[2] == 4:
            alpha = (wm_resized[:, :, 3].astype(np.float32) / 255.0) * self.watermark_opacity
            alpha = alpha[:, :, np.newaxis]
            wm_bgr = wm_resized[:, :, :3]
            blended = (wm_bgr * alpha + roi * (1.0 - alpha)).astype(np.uint8)
            frame[y1:y2, x1:x2] = blended
        else:
            blended = cv2.addWeighted(wm_resized, self.watermark_opacity, roi, 1.0 - self.watermark_opacity, 0)
            frame[y1:y2, x1:x2] = blended

        return frame

    def _apply_tally_light(self, frame):
        """Displays subtle broadcast on-air or recording status badge."""
        h, w = frame.shape[:2]
        if self.is_recording:
            elapsed = int(time.time() - self.record_start_time)
            m, s = divmod(elapsed, 60)
            text = f"REC {m:02d}:{s:02d}"
            bg_color = (30, 20, 180) # Glowing Crimson Red
            dot_color = (40, 40, 255)
        elif self.vcam_active:
            text = f"ON AIR"
            bg_color = (40, 120, 30) # Emerald / Cyan Broadcast
            dot_color = (0, 255, 120)
        else:
            return frame

        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = max(0.42, w * 0.00035)
        thickness = 1
        (tw, th), baseline = cv2.getTextSize(text, font, font_scale, thickness)

        badge_w = tw + 28
        badge_h = th + 14
        bx1 = 20
        by1 = 20
        bx2 = bx1 + badge_w
        by2 = by1 + badge_h

        overlay = frame.copy()
        cv2.rectangle(overlay, (bx1, by1), (bx2, by2), (15, 18, 24), -1)
        cv2.rectangle(overlay, (bx1, by1), (bx2, by2), bg_color, 1)
        frame = cv2.addWeighted(overlay, 0.78, frame, 0.22, 0)

        # Glowing dot
        dot_cx = bx1 + 10
        dot_cy = by1 + badge_h // 2
        cv2.circle(frame, (dot_cx, dot_cy), 4, dot_color, -1)
        cv2.putText(frame, text, (bx1 + 20, by1 + th + 4), font, font_scale, (255, 255, 255), thickness, cv2.LINE_AA)
        return frame

    def take_snapshot(self, output_dir=None):
        """Captures pristine processed frame to disk instantly with timestamp."""
        frame = self.get_current_frame(for_preview=False)
        if frame is None:
            return None, "No active camera frame available"

        if output_dir is None:
            output_dir = os.path.join(os.path.dirname(__file__), "recordings", "snapshots")
        os.makedirs(output_dir, exist_ok=True)

        ts = time.strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(output_dir, f"Snapshot_{ts}.png")
        cv2.imwrite(filename, frame)
        return filename, None

    def _get_person_mask(self, frame):
        """Runs MediaPipe Selfie Segmentation for crisp hair/shoulder cutout without a green screen."""
        if self.segmenter is None:
            return None
        h, w = frame.shape[:2]
        # Downscale for ultra-fast inference (TFLite internally uses 256x256)
        small_rgb = cv2.cvtColor(cv2.resize(frame, (320, 180)), cv2.COLOR_BGR2RGB)
        mp_img = self._mp_image_cls(image_format=self._mp_image_fmt, data=small_rgb)
        with self.seg_lock:
            res = self.segmenter.segment(mp_img)
        if not res.confidence_masks:
            return None
        mask_small = res.confidence_masks[0].numpy_view().squeeze()
        mask = cv2.resize(mask_small, (w, h), interpolation=cv2.INTER_LINEAR)
        # Temporal smoothing to eliminate edge flicker
        if self._prev_person_mask is not None and self._prev_person_mask.shape == mask.shape:
            mask = 0.65 * mask + 0.35 * self._prev_person_mask
        self._prev_person_mask = mask
        # Soft edge feathering + crisp foreground matting (keeps face/glasses 100% solid)
        mask = cv2.GaussianBlur(mask, (5, 5), 0)
        mask = np.clip((mask - 0.15) / 0.70, 0.0, 1.0)
        return mask[:, :, np.newaxis]

    def _apply_ai_background(self, frame):
        """Applies green-screen-free AI virtual background (blur, custom image, or studio slate)."""
        alpha = self._get_person_mask(frame)
        if alpha is None:
            return frame
        h, w = frame.shape[:2]
        if self.ai_bg_mode == "blur":
            k = self.blur_intensity | 1
            bg = cv2.GaussianBlur(frame, (k, k), 0)
        elif self.ai_bg_mode == "image" and self.ai_bg_image and os.path.isfile(self.ai_bg_image):
            bg = cv2.imread(self.ai_bg_image)
            bg = cv2.resize(bg, (w, h))
        else: # "slate" or fallback
            bg = np.zeros((h, w, 3), dtype=np.uint8)
            bg[:, :] = (32, 26, 22)
        return (frame * alpha + bg * (1.0 - alpha)).astype(np.uint8)

    def _load_cube_lut(self, path):
        """Parses a standard 3D .cube LUT file into a (N, N, N, 3) BGR float32 lookup table."""
        try:
            size = 0
            data = []
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith("#") or line.startswith("TITLE") or line.startswith("DOMAIN_"):
                        continue
                    if line.startswith("LUT_3D_SIZE"):
                        size = int(line.split()[1])
                        continue
                    parts = line.split()
                    if len(parts) == 3:
                        # .cube stores R G B in [0, 1]; convert to B G R for OpenCV
                        r, g, b = float(parts[0]), float(parts[1]), float(parts[2])
                        data.append([b, g, r])
            if size > 1 and len(data) == size ** 3:
                return np.array(data, dtype=np.float32).reshape((size, size, size, 3))
        except Exception as e:
            print(f"LUT parse error: {e}")
        return None

    def _build_preset_lut(self, preset):
        """Generates fast built-in 17x17x17 3D cinema LUTs procedurally."""
        n = 17
        grid = np.linspace(0.0, 1.0, n, dtype=np.float32)
        # BGR grid ordering matching [b, g, r]
        b, g, r = np.meshgrid(grid, grid, grid, indexing='ij')
        if preset == "teal_orange":
            # Push shadows toward teal, highlights toward warm orange
            luma = 0.299 * r + 0.587 * g + 0.114 * b
            r_out = np.clip(r + 0.14 * luma - 0.06 * (1.0 - luma), 0.0, 1.0)
            g_out = np.clip(g + 0.02 * np.sin(luma * np.pi), 0.0, 1.0)
            b_out = np.clip(b + 0.12 * (1.0 - luma) - 0.10 * luma, 0.0, 1.0)
        elif preset == "kodak_warm":
            r_out = np.clip(r * 1.06 + 0.03, 0.0, 1.0)
            g_out = np.clip(g * 1.01 + 0.01, 0.0, 1.0)
            b_out = np.clip(b * 0.90 + 0.02, 0.0, 1.0)
        else: # matte_cinema
            r_out = np.clip(0.06 + r * 0.90, 0.0, 1.0)
            g_out = np.clip(0.06 + g * 0.90, 0.0, 1.0)
            b_out = np.clip(0.08 + b * 0.88, 0.0, 1.0)
        return np.stack([b_out, g_out, r_out], axis=-1).astype(np.float32)

    def _apply_lut(self, frame):
        """Applies 3D LUT via vectorized trilinear interpolation."""
        lut = self.lut_table
        n = lut.shape[0]
        norm = frame.astype(np.float32) * ((n - 1) / 255.0)
        b_idx = np.clip(norm[:, :, 0], 0, n - 1.001)
        g_idx = np.clip(norm[:, :, 1], 0, n - 1.001)
        r_idx = np.clip(norm[:, :, 2], 0, n - 1.001)

        b0 = np.floor(b_idx).astype(np.int32)
        g0 = np.floor(g_idx).astype(np.int32)
        r0 = np.floor(r_idx).astype(np.int32)
        b1, g1, r1 = b0 + 1, g0 + 1, r0 + 1

        fb = (b_idx - b0)[:, :, np.newaxis]
        fg = (g_idx - g0)[:, :, np.newaxis]
        fr = (r_idx - r0)[:, :, np.newaxis]

        c000 = lut[b0, g0, r0]
        c001 = lut[b0, g0, r1]
        c010 = lut[b0, g1, r0]
        c011 = lut[b0, g1, r1]
        c100 = lut[b1, g0, r0]
        c101 = lut[b1, g0, r1]
        c110 = lut[b1, g1, r0]
        c111 = lut[b1, g1, r1]

        c00 = c000 * (1 - fr) + c001 * fr
        c01 = c010 * (1 - fr) + c011 * fr
        c10 = c100 * (1 - fr) + c101 * fr
        c11 = c110 * (1 - fr) + c111 * fr

        c0 = c00 * (1 - fg) + c01 * fg
        c1 = c10 * (1 - fg) + c11 * fg
        graded = np.clip((c0 * (1 - fb) + c1 * fb) * 255.0, 0, 255).astype(np.uint8)

        if self.lut_intensity < 0.99:
            return cv2.addWeighted(graded, self.lut_intensity, frame, 1.0 - self.lut_intensity, 0)
        return graded

    def _apply_bokeh_blur(self, frame):
        # Prefer crisp MediaPipe AI person segmentation when available
        alpha = self._get_person_mask(frame)
        k = self.blur_intensity | 1
        blurred = cv2.GaussianBlur(frame, (k, k), 0)
        if alpha is not None:
            return (frame * alpha + blurred * (1.0 - alpha)).astype(np.uint8)

        if self.face_cascade is None:
            return blurred
            
        h, w = frame.shape[:2]
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        small = cv2.resize(gray, (0, 0), fx=0.5, fy=0.5)
        faces = self.face_cascade.detectMultiScale(small, scaleFactor=1.2, minNeighbors=4, minSize=(30, 30))
        if len(faces) == 0:
            return frame
            
        mask = np.zeros((h, w), dtype=np.uint8)
        for (fx, fy, fw, fh) in faces:
            x, y, fw_up, fh_up = fx * 2, fy * 2, fw * 2, fh * 2
            center = (x + fw_up // 2, y + int(fh_up * 0.6))
            axes = (int(fw_up * 0.95), int(fh_up * 1.25))
            cv2.ellipse(mask, center, axes, 0, 0, 360, 255, -1)
            
        mask = cv2.GaussianBlur(mask, (35, 35), 0)
        alpha = (mask.astype(np.float32) / 255.0)[:, :, np.newaxis]
        return (frame * alpha + blurred * (1.0 - alpha)).astype(np.uint8)

    def start_recording(self, output_path, fps=30):
        with self.record_lock:
            if self.is_recording:
                return False, "Already recording"
            fourcc = cv2.VideoWriter_fourcc(*'mp4v')
            self.recorder = cv2.VideoWriter(output_path, fourcc, fps, (self.target_width, self.target_height))
            if not self.recorder.isOpened():
                return False, "Failed to initialize MP4 video writer"
            self.is_recording = True
            self.record_filename = output_path
            self.record_start_time = time.time()
            self.record_frames = 0
            return True, output_path

    def stop_recording(self):
        with self.record_lock:
            if not self.is_recording:
                return None, 0
            self.is_recording = False
            if self.recorder:
                self.recorder.release()
                self.recorder = None
            duration = time.time() - self.record_start_time
            return self.record_filename, duration

    def _composite_scene(self, cam1, cam2):
        """Composites Cam 1 and Cam 2 according to active multi-cam scene_mode."""
        if self.scene_mode == "cam2":
            return cam2 if cam2 is not None else cam1
        if self.scene_mode == "pip" and cam1 is not None and cam2 is not None:
            out = cam1.copy()
            h, w = out.shape[:2]
            pip_w = max(160, int(w * 0.28))
            pip_h = max(90, int(pip_w * (cam2.shape[0] / cam2.shape[1])))
            if pip_w + 40 < w and pip_h + 40 < h:
                pip_img = cv2.resize(cam2, (pip_w, pip_h), interpolation=cv2.INTER_AREA)
                x2, y2 = w - 24, h - 24
                x1, y1 = x2 - pip_w, y2 - pip_h
                cv2.rectangle(out, (x1 - 3, y1 - 3), (x2 + 3, y2 + 3), (0, 242, 254), 3)
                out[y1:y2, x1:x2] = pip_img
            return out
        if self.scene_mode == "split" and cam1 is not None and cam2 is not None:
            h, w = cam1.shape[:2]
            half_w = w // 2
            left = cv2.resize(cam1, (half_w, h), interpolation=cv2.INTER_AREA)
            right = cv2.resize(cam2, (w - half_w, h), interpolation=cv2.INTER_AREA)
            out = np.hstack([left, right])
            cv2.line(out, (half_w, 0), (half_w, h), (0, 242, 254), 2)
            return out
        return cam1

    def get_current_frame(self, target_resolution=None, for_preview=False):
        with self.raw_frame_lock:
            cam1 = self.cam_frames.get("cam1")
            if cam1 is None:
                cam1 = self.latest_raw_frame
            cam2 = self.cam_frames.get("cam2")
            cam1_cp = cam1.copy() if cam1 is not None else None
            cam2_cp = cam2.copy() if cam2 is not None else None

        frame = self._composite_scene(cam1_cp, cam2_cp)
        if frame is not None:
            processed = self.process_frame(frame, for_preview=for_preview)
            if target_resolution:
                tw, th = target_resolution
                processed = cv2.resize(processed, (tw, th), interpolation=cv2.INTER_LINEAR)
            return processed
        else:
            tw = target_resolution[0] if target_resolution else self.target_width
            th = target_resolution[1] if target_resolution else self.target_height
            return self._generate_test_card(tw, th)

    def _generate_test_card(self, width, height):
        img = np.zeros((height, width, 3), dtype=np.uint8)
        for y in range(height):
            ratio = y / height
            b = int(20 + 8 * ratio)
            g = int(24 + 10 * ratio)
            r = int(32 + 12 * ratio)
            img[y, :] = (b, g, r)
            
        font = cv2.FONT_HERSHEY_SIMPLEX
        title = "OPENCAM STUDIO PRO"
        sub = "Standby | Connect phone via Browser QR, Wi-Fi IP, or USB"
        time_str = time.strftime("%H:%M:%S")
        
        cv2.putText(img, title, (width // 2 - 210, height // 2 - 20), font, 1.2, (255, 180, 50), 2, cv2.LINE_AA)
        cv2.putText(img, sub, (width // 2 - 270, height // 2 + 30), font, 0.65, (180, 180, 180), 1, cv2.LINE_AA)
        cv2.putText(img, time_str, (width // 2 - 50, height // 2 + 75), font, 0.7, (100, 220, 120), 2, cv2.LINE_AA)
        
        cv2.line(img, (50, 50), (120, 50), (255, 180, 50), 2)
        cv2.line(img, (50, 50), (50, 120), (255, 180, 50), 2)
        cv2.line(img, (width - 50, 50), (width - 120, 50), (255, 180, 50), 2)
        cv2.line(img, (width - 50, 50), (width - 50, 120), (255, 180, 50), 2)
        return img

    def start_virtual_camera(self, width=1920, height=1080, fps=30, backend="obs"):
        if self.vcam_active:
            return True
        self.target_width = width
        self.target_height = height
        self.target_fps = fps
        self.vcam_backend = backend
        
        try:
            self.vcam = pyvirtualcam.Camera(
                width=width, 
                height=height, 
                fps=fps, 
                fmt=PixelFormat.BGR,
                backend=backend
            )
            self.vcam_active = True
            self.virtualcam_thread = threading.Thread(target=self._virtualcam_worker, daemon=True)
            self.virtualcam_thread.start()
            return True
        except Exception as e:
            print(f"Error starting virtual camera ({backend}): {e}")
            self.vcam_active = False
            return False

    def stop_virtual_camera(self):
        self.vcam_active = False
        if self.virtualcam_thread and self.virtualcam_thread.is_alive():
            self.virtualcam_thread.join(timeout=1.0)
        if self.vcam:
            try:
                self.vcam.close()
            except Exception:
                pass
            self.vcam = None

    def _virtualcam_worker(self):
        frame_interval = 1.0 / self.target_fps
        while self.vcam_active and self.vcam:
            start_t = time.time()
            frame = self.get_current_frame(target_resolution=(self.target_width, self.target_height), for_preview=False)
            if frame is not None and self.vcam:
                try:
                    self.vcam.send(frame)
                except Exception as e:
                    print(f"VirtualCam send error: {e}")
                    break
                    
            elapsed = time.time() - start_t
            sleep_time = max(0.001, frame_interval - elapsed)
            time.sleep(sleep_time)
        self.vcam_active = False
