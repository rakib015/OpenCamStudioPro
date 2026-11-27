import sys
import os
import time
import cv2
import numpy as np

from PySide6.QtCore import Qt, QTimer, QThread, Signal, Slot, QSize, QPoint
from PySide6.QtGui import QImage, QPixmap, QIcon, QFont, QColor, QPainter, QPolygon, QShortcut, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QLabel, QPushButton, QLineEdit, QComboBox, QSlider, QCheckBox,
    QTabWidget, QGroupBox, QFrame, QFileDialog, QSplitter, QMessageBox,
    QProgressBar, QSystemTrayIcon, QMenu, QScrollArea, QTextEdit, QSizePolicy
)

from video_engine import VideoEngine
from audio_engine import AudioEngine
from server import MobileServer
from adb_helper import ADBHelper
from scanner import NetworkScanner
import config

STUDIO_STYLE = """
QMainWindow {
    background-color: #0b0d12;
}
QWidget {
    color: #e2e8f0;
    font-family: 'Segoe UI', system-ui, sans-serif;
    font-size: 13px;
}
QFrame#sidebar {
    background-color: #12151c;
    border-right: 1px solid #1f2533;
}
QFrame#viewport_container {
    background-color: #07080a;
}
QTabWidget::pane {
    border: 1px solid #1f2533;
    background: #12151c;
    border-radius: 8px;
}
QTabBar::tab {
    background: #0d0f15;
    color: #8892b0;
    padding: 7px 10px;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    font-weight: 600;
    font-size: 12px;
}
QTabBar::tab:selected {
    background: #1b202c;
    color: #00f2fe;
    border-bottom: 2px solid #00f2fe;
}
QGroupBox {
    border: 1px solid #1f2533;
    border-radius: 8px;
    margin-top: 12px;
    padding: 10px 8px 8px 8px;
    font-weight: 700;
    font-size: 11px;
    color: #cbd5e1;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 10px;
    padding: 0 5px;
    color: #00f2fe;
}
QSplitter::handle {
    background-color: #1f2533;
    width: 2px;
}
QSplitter::handle:hover {
    background-color: #00f2fe;
}
QLineEdit, QComboBox {
    background-color: #171b26;
    border: 1px solid #283145;
    border-radius: 6px;
    padding: 5px 8px;
    color: #ffffff;
}
QLineEdit:focus, QComboBox:focus {
    border: 1px solid #00f2fe;
}
QPushButton {
    background: #1b212f;
    border: 1px solid #283145;
    border-radius: 6px;
    padding: 7px 12px;
    color: #f1f5f9;
    font-weight: 600;
}
QPushButton:hover {
    background: #252d40;
    border-color: #3b4866;
}
QPushButton:pressed {
    background: #141822;
}
QPushButton#btn_primary {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00c6ff, stop:1 #0072ff);
    color: #04101d;
    border: none;
    font-weight: 700;
}
QPushButton#btn_primary:hover {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #1ad0ff, stop:1 #1e85ff);
}
QPushButton#btn_record_active {
    background: #ff4757;
    color: #ffffff;
    font-weight: 800;
    border: none;
}
QPushButton#btn_vcam_active {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00f2fe, stop:1 #4facfe);
    color: #031525;
    font-weight: 700;
    border: none;
}
QPushButton#btn_vcam_inactive {
    background: #1f2533;
    color: #94a3b8;
    border: 1px solid #2d364a;
}
QSlider::groove:horizontal {
    height: 5px;
    background: #1a1f2c;
    border-radius: 2px;
}
QSlider::sub-page:horizontal {
    background: #00f2fe;
    border-radius: 2px;
}
QSlider::handle:horizontal {
    background: #ffffff;
    border: 2px solid #00c6ff;
    width: 14px;
    margin-top: -5px;
    margin-bottom: -5px;
    border-radius: 7px;
}
QProgressBar {
    background-color: #171b26;
    border: 1px solid #283145;
    border-radius: 4px;
    text-align: center;
    height: 8px;
}
QProgressBar::chunk {
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #00f2fe, stop:0.7 #00ff88, stop:0.9 #ffb300, stop:1.0 #ff4757);
    border-radius: 3px;
}
QScrollArea {
    border: none;
    background: transparent;
}
"""

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("OpenCam Studio Pro by MOTAVAI - Private Local Virtual Camera & Mic")
        self.resize(1380, 880)
        self.setStyleSheet(STUDIO_STYLE)

        self.cfg = config.load_config()
        self.engine = VideoEngine()
        self.audio = AudioEngine()
        self.adb = ADBHelper()
        self.server = None
        self.chroma_bg_path = None
        self.ai_bg_path = None
        self.lut_path = None
        self.watermark_path = None
        self.shutter_flash_frames = 0
        self.final_record_filename = None
        self.temp_video_filename = None
        self.temp_audio_filename = None
        self.popout_window = None
        self.lbl_popout_video = None

        self._setup_ui()
        self._setup_hotkeys()
        self._load_saved_settings()
        self._start_preview_timer()
        self._init_mobile_server()
        self._setup_tray()

    def _make_scroll_tab(self):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        scroll.setWidget(content)
        return scroll, layout

    def _fit_combo(self, combo):
        combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
        combo.setMinimumContentsLength(10)
        combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        return combo

    def _setup_ui(self):
        main_widget = QWidget()
        self.setCentralWidget(main_widget)
        main_layout = QHBoxLayout(main_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        splitter = QSplitter(Qt.Horizontal)
        main_layout.addWidget(splitter)

        # Left Control Sidebar (Tabbed Deck + Pinned Broadcast Dock)
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setMinimumWidth(400)
        sidebar.resize(450, 880)
        sidebar_root = QVBoxLayout(sidebar)
        sidebar_root.setContentsMargins(12, 12, 12, 12)
        sidebar_root.setSpacing(8)

        # Brand header
        brand_layout = QHBoxLayout()
        lbl_brand = QLabel("OPENCAM STUDIO")
        lbl_brand.setFont(QFont("Segoe UI", 15, QFont.Bold))
        lbl_brand.setStyleSheet("color: #00f2fe; letter-spacing: 0.5px;")
        lbl_badge = QLabel("by MOTAVAI")
        lbl_badge.setStyleSheet("background: #00f2fe; color: #04101d; font-weight: bold; border-radius: 4px; padding: 2px 6px; font-size: 10px;")
        brand_layout.addWidget(lbl_brand)
        brand_layout.addWidget(lbl_badge)
        brand_layout.addStretch()
        sidebar_root.addLayout(brand_layout)

        # 1-Click Studio Preset Selector
        preset_layout = QHBoxLayout()
        preset_layout.addWidget(QLabel("Preset:"))
        self.combo_presets = self._fit_combo(QComboBox())
        self.combo_presets.addItems([
            "Custom Profile",
            "Zoom & Business (1080p)",
            "Twitch & Gaming (60fps)",
            "Cinematic Podcast",
            "YouTube 4K Creator",
            "Moody Noir Film (B&W)",
            "Raw Clean Pass-Through"
        ])
        self.combo_presets.currentIndexChanged.connect(self._apply_preset)
        preset_layout.addWidget(self.combo_presets, 1)
        sidebar_root.addLayout(preset_layout)

        # Main Workspace Tabs (Prevents cramped scrolling & horizontal clipping)
        self.main_tabs = QTabWidget()

        # --- TAB 1: CONNECT & SCENES ---
        tab_conn, lay_conn = self._make_scroll_tab()
        self.tabs = QTabWidget()
        self.tabs.addTab(self._create_mobile_web_tab(), "QR / Wi-Fi")
        self.tabs.addTab(self._create_droidcam_tab(), "IP Cam")
        self.tabs.addTab(self._create_usb_tab(), "USB")
        self.tabs.addTab(self._create_teleprompter_tab(), "Prompter")
        lay_conn.addWidget(self.tabs)

        # Multi-Cam Scene Switcher (2x2 Grid so buttons never clip)
        scene_group = QGroupBox("MULTI-CAM SCENES (F1 - F4)")
        scene_layout = QVBoxLayout(scene_group)
        scene_layout.setSpacing(6)
        scene_grid = QGridLayout()
        scene_grid.setSpacing(6)
        self.btn_scene_cam1 = QPushButton("Cam 1 (F1)")
        self.btn_scene_cam2 = QPushButton("Cam 2 (F2)")
        self.btn_scene_pip = QPushButton("PiP (F3)")
        self.btn_scene_split = QPushButton("Split (F4)")
        self.btn_scene_cam1.clicked.connect(lambda: self._set_scene_mode("cam1"))
        self.btn_scene_cam2.clicked.connect(lambda: self._set_scene_mode("cam2"))
        self.btn_scene_pip.clicked.connect(lambda: self._set_scene_mode("pip"))
        self.btn_scene_split.clicked.connect(lambda: self._set_scene_mode("split"))
        scene_grid.addWidget(self.btn_scene_cam1, 0, 0)
        scene_grid.addWidget(self.btn_scene_cam2, 0, 1)
        scene_grid.addWidget(self.btn_scene_pip, 1, 0)
        scene_grid.addWidget(self.btn_scene_split, 1, 1)
        scene_layout.addLayout(scene_grid)

        self.chk_local_cam2 = QCheckBox("Use PC Webcam #0 as Cam 2 (PiP / Split)")
        self.chk_local_cam2.toggled.connect(self._toggle_local_cam2)
        scene_layout.addWidget(self.chk_local_cam2)
        lay_conn.addWidget(scene_group)

        # Remote Phone Hardware Controls
        remote_group = QGroupBox("REMOTE PHONE CONTROLS")
        remote_layout = QVBoxLayout(remote_group)
        remote_btns = QHBoxLayout()
        self.btn_remote_torch = QPushButton("⚡ Torch")
        self.btn_remote_torch.clicked.connect(self._remote_toggle_torch)
        self.btn_remote_lens = QPushButton("🔄 Flip")
        self.btn_remote_lens.clicked.connect(self._remote_switch_camera)
        self.btn_remote_focus = QPushButton("🎯 AF Lock")
        self.btn_remote_focus.setCheckable(True)
        self.btn_remote_focus.clicked.connect(self._remote_toggle_focus)
        remote_btns.addWidget(self.btn_remote_torch)
        remote_btns.addWidget(self.btn_remote_lens)
        remote_btns.addWidget(self.btn_remote_focus)
        remote_layout.addLayout(remote_btns)

        hw_zoom_row = QHBoxLayout()
        hw_zoom_row.addWidget(QLabel("Optical Zoom:"))
        self.slider_hw_zoom = QSlider(Qt.Horizontal)
        self.slider_hw_zoom.setRange(10, 50)
        self.slider_hw_zoom.setValue(10)
        self.slider_hw_zoom.valueChanged.connect(self._remote_set_zoom)
        hw_zoom_row.addWidget(self.slider_hw_zoom)
        remote_layout.addLayout(hw_zoom_row)

        hw_exp_row = QHBoxLayout()
        hw_exp_row.addWidget(QLabel("Exposure EV:"))
        self.slider_hw_exposure = QSlider(Qt.Horizontal)
        self.slider_hw_exposure.setRange(-20, 20)
        self.slider_hw_exposure.setValue(0)
        self.slider_hw_exposure.valueChanged.connect(self._remote_set_exposure)
        hw_exp_row.addWidget(self.slider_hw_exposure)
        remote_layout.addLayout(hw_exp_row)
        lay_conn.addWidget(remote_group)
        lay_conn.addStretch()
        self.main_tabs.addTab(tab_conn, "Connect")

        # --- TAB 2: STUDIO & AI ---
        tab_ai, lay_ai = self._make_scroll_tab()
        ai_group = QGroupBox("AI & STUDIO SUITE")
        ai_layout = QVBoxLayout(ai_group)
        ai_layout.setSpacing(6)

        self.chk_auto_framing = QCheckBox("Center Stage (Face Tracking)")
        self.chk_auto_framing.setStyleSheet("color: #00f2fe; font-weight: bold;")
        self.chk_auto_framing.toggled.connect(self._on_adjustments_changed)
        self.chk_auto_wb = QCheckBox("Auto White Balance")
        self.chk_auto_wb.toggled.connect(self._on_adjustments_changed)
        self.chk_tally = QCheckBox("Broadcast On-Air / REC Tally Badge")
        self.chk_tally.setChecked(True)
        self.chk_tally.toggled.connect(self._on_adjustments_changed)
        ai_layout.addWidget(self.chk_auto_framing)
        ai_layout.addWidget(self.chk_auto_wb)
        ai_layout.addWidget(self.chk_tally)

        filter_row = QHBoxLayout()
        filter_row.addWidget(QLabel("Look:"))
        self.combo_filter = self._fit_combo(QComboBox())
        self.combo_filter.addItems([
            "Normal (Clean)",
            "Bokeh Background Blur",
            "Studio Beauty (Smooth)",
            "Crisp & Sharp",
            "Cinema Noir (B&W)",
            "Warm Golden Hour",
            "Cool Tech Studio"
        ])
        self.combo_filter.currentIndexChanged.connect(self._on_adjustments_changed)
        filter_row.addWidget(self.combo_filter, 1)
        ai_layout.addLayout(filter_row)

        grid_row = QHBoxLayout()
        grid_row.addWidget(QLabel("Grid:"))
        self.combo_grid = self._fit_combo(QComboBox())
        self.combo_grid.addItems(["None", "Rule of Thirds", "Crosshair", "Safe Margins"])
        self.combo_grid.currentIndexChanged.connect(self._on_adjustments_changed)
        grid_row.addWidget(self.combo_grid, 1)
        ai_layout.addLayout(grid_row)

        aibg_row = QHBoxLayout()
        aibg_row.addWidget(QLabel("AI BG:"))
        self.combo_ai_bg = self._fit_combo(QComboBox())
        self.combo_ai_bg.addItems(["Off", "AI Portrait Bokeh", "AI Custom Image", "AI Studio Slate"])
        self.combo_ai_bg.currentIndexChanged.connect(self._on_adjustments_changed)
        self.btn_ai_bg_img = QPushButton("Image...")
        self.btn_ai_bg_img.setFixedWidth(75)
        self.btn_ai_bg_img.clicked.connect(self._choose_ai_bg)
        aibg_row.addWidget(self.combo_ai_bg, 1)
        aibg_row.addWidget(self.btn_ai_bg_img)
        ai_layout.addLayout(aibg_row)
        lay_ai.addWidget(ai_group)

        # Lower-Third Studio Banner Group
        lt_group = QGroupBox("LOWER-THIRD BANNER")
        lt_layout = QVBoxLayout(lt_group)
        lt_layout.setSpacing(6)
        self.chk_lt = QCheckBox("Enable Lower-Third Name Banner")
        self.chk_lt.toggled.connect(self._on_adjustments_changed)
        lt_layout.addWidget(self.chk_lt)

        lt_row1 = QHBoxLayout()
        lt_row1.addWidget(QLabel("Name:"))
        self.txt_lt_name = QLineEdit("YOUR NAME")
        self.txt_lt_name.textChanged.connect(self._on_adjustments_changed)
        lt_row1.addWidget(self.txt_lt_name)
        lt_layout.addLayout(lt_row1)

        lt_row2 = QHBoxLayout()
        lt_row2.addWidget(QLabel("Title:"))
        self.txt_lt_sub = QLineEdit("Presenter / Specialist")
        self.txt_lt_sub.textChanged.connect(self._on_adjustments_changed)
        lt_row2.addWidget(self.txt_lt_sub)
        lt_layout.addLayout(lt_row2)

        lt_theme_row = QHBoxLayout()
        lt_theme_row.addWidget(QLabel("Theme:"))
        self.combo_lt_theme = self._fit_combo(QComboBox())
        self.combo_lt_theme.addItems(["Cyber Cyan", "Studio Gold", "Crimson", "Minimal Dark"])
        self.combo_lt_theme.currentIndexChanged.connect(self._on_adjustments_changed)
        lt_theme_row.addWidget(self.combo_lt_theme, 1)
        lt_layout.addLayout(lt_theme_row)
        lay_ai.addWidget(lt_group)

        # Custom Channel Logo / Watermark Group
        wm_group = QGroupBox("LOGO / WATERMARK")
        wm_layout = QVBoxLayout(wm_group)
        wm_layout.setSpacing(6)
        self.chk_watermark = QCheckBox("Enable Logo Overlay")
        self.chk_watermark.toggled.connect(self._on_adjustments_changed)
        wm_layout.addWidget(self.chk_watermark)

        wm_file_row = QHBoxLayout()
        self.lbl_logo_path = QLabel("Logo: None")
        self.lbl_logo_path.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.btn_choose_logo = QPushButton("Choose...")
        self.btn_choose_logo.clicked.connect(self._choose_watermark_logo)
        self.btn_reset_logo = QPushButton("Reset")
        self.btn_reset_logo.setFixedWidth(55)
        self.btn_reset_logo.clicked.connect(self._reset_watermark_logo)
        wm_file_row.addWidget(self.lbl_logo_path, 1)
        wm_file_row.addWidget(self.btn_choose_logo)
        wm_file_row.addWidget(self.btn_reset_logo)
        wm_layout.addLayout(wm_file_row)

        wm_pos_row = QHBoxLayout()
        wm_pos_row.addWidget(QLabel("Pos:"))
        self.combo_wm_pos = self._fit_combo(QComboBox())
        self.combo_wm_pos.addItems(["Top-Right", "Top-Left", "Bottom-Right", "Bottom-Left"])
        self.combo_wm_pos.currentIndexChanged.connect(self._on_adjustments_changed)
        wm_pos_row.addWidget(self.combo_wm_pos, 1)
        wm_layout.addLayout(wm_pos_row)

        wm_opacity_row = QHBoxLayout()
        wm_opacity_row.addWidget(QLabel("Opacity:"))
        self.slider_wm_opacity = QSlider(Qt.Horizontal)
        self.slider_wm_opacity.setRange(10, 100)
        self.slider_wm_opacity.setValue(85)
        self.slider_wm_opacity.valueChanged.connect(self._on_adjustments_changed)
        wm_opacity_row.addWidget(self.slider_wm_opacity)
        wm_layout.addLayout(wm_opacity_row)

        wm_scale_row = QHBoxLayout()
        wm_scale_row.addWidget(QLabel("Size:"))
        self.slider_wm_scale = QSlider(Qt.Horizontal)
        self.slider_wm_scale.setRange(5, 35)
        self.slider_wm_scale.setValue(15)
        self.slider_wm_scale.valueChanged.connect(self._on_adjustments_changed)
        wm_scale_row.addWidget(self.slider_wm_scale)
        wm_layout.addLayout(wm_scale_row)
        lay_ai.addWidget(wm_group)
        lay_ai.addStretch()
        self.main_tabs.addTab(tab_ai, "Studio & AI")

        # --- TAB 3: COLOR & FX ---
        tab_fx, lay_fx = self._make_scroll_tab()
        lut_group = QGroupBox("CINEMA 3D LUT GRADING")
        lut_layout = QVBoxLayout(lut_group)
        lut_layout.setSpacing(6)
        lut_row = QHBoxLayout()
        lut_row.addWidget(QLabel("LUT:"))
        self.combo_lut = self._fit_combo(QComboBox())
        self.combo_lut.addItems(["None", "Teal & Orange", "Kodak Warm", "Matte Film", "Custom .cube"])
        self.combo_lut.currentIndexChanged.connect(self._on_adjustments_changed)
        self.btn_load_lut = QPushButton("Load .cube")
        self.btn_load_lut.setFixedWidth(85)
        self.btn_load_lut.clicked.connect(self._choose_lut_file)
        lut_row.addWidget(self.combo_lut, 1)
        lut_row.addWidget(self.btn_load_lut)
        lut_layout.addLayout(lut_row)

        lut_int_row = QHBoxLayout()
        lut_int_row.addWidget(QLabel("Intensity:"))
        self.slider_lut_intensity = QSlider(Qt.Horizontal)
        self.slider_lut_intensity.setRange(0, 100)
        self.slider_lut_intensity.setValue(80)
        self.slider_lut_intensity.valueChanged.connect(self._on_adjustments_changed)
        lut_int_row.addWidget(self.slider_lut_intensity)
        lut_layout.addLayout(lut_int_row)
        lay_fx.addWidget(lut_group)

        # Virtual Soft Ring Light
        light_group = QGroupBox("VIRTUAL SOFT RING LIGHT")
        light_layout = QVBoxLayout(light_group)
        light_layout.setSpacing(6)
        self.chk_studio_light = QCheckBox("Enable Soft Portrait Fill Light")
        self.chk_studio_light.setStyleSheet("color: #ffb300; font-weight: bold;")
        self.chk_studio_light.toggled.connect(self._on_adjustments_changed)
        light_layout.addWidget(self.chk_studio_light)

        light_ctrl_row = QHBoxLayout()
        light_ctrl_row.addWidget(QLabel("Tone:"))
        self.combo_light_temp = self._fit_combo(QComboBox())
        self.combo_light_temp.addItems(["Warm Golden (3200K)", "Daylight (5000K)", "Cool Studio (6500K)"])
        self.combo_light_temp.currentIndexChanged.connect(self._on_adjustments_changed)
        light_ctrl_row.addWidget(self.combo_light_temp, 1)
        light_layout.addLayout(light_ctrl_row)

        light_slider_row = QHBoxLayout()
        light_slider_row.addWidget(QLabel("Intensity:"))
        self.slider_light_intensity = QSlider(Qt.Horizontal)
        self.slider_light_intensity.setRange(5, 100)
        self.slider_light_intensity.setValue(40)
        self.slider_light_intensity.valueChanged.connect(self._on_adjustments_changed)
        light_slider_row.addWidget(self.slider_light_intensity)
        light_layout.addLayout(light_slider_row)
        lay_fx.addWidget(light_group)

        # Chroma Key
        chroma_group = QGroupBox("GREEN SCREEN (CHROMA KEY)")
        chroma_layout = QVBoxLayout(chroma_group)
        chroma_layout.setSpacing(6)
        self.chk_chroma = QCheckBox("Enable Green Screen Replacement")
        self.chk_chroma.setStyleSheet("color: #00ff88; font-weight: bold;")
        self.chk_chroma.toggled.connect(self._on_adjustments_changed)
        chroma_layout.addWidget(self.chk_chroma)

        bg_row = QHBoxLayout()
        self.lbl_chroma_path = QLabel("BG: Default Slate")
        self.lbl_chroma_path.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.btn_chroma_bg = QPushButton("Image...")
        self.btn_chroma_bg.clicked.connect(self._choose_chroma_bg)
        self.btn_chroma_reset = QPushButton("Reset")
        self.btn_chroma_reset.setFixedWidth(55)
        self.btn_chroma_reset.clicked.connect(self._reset_chroma_bg)
        bg_row.addWidget(self.lbl_chroma_path, 1)
        bg_row.addWidget(self.btn_chroma_bg)
        bg_row.addWidget(self.btn_chroma_reset)
        chroma_layout.addLayout(bg_row)

        tol_row = QHBoxLayout()
        tol_row.addWidget(QLabel("Sensitivity:"))
        self.slider_chroma_tol = QSlider(Qt.Horizontal)
        self.slider_chroma_tol.setRange(15, 80)
        self.slider_chroma_tol.setValue(40)
        self.slider_chroma_tol.valueChanged.connect(self._on_adjustments_changed)
        tol_row.addWidget(self.slider_chroma_tol)
        chroma_layout.addLayout(tol_row)
        lay_fx.addWidget(chroma_group)

        # Image & Sensor Adjustments
        adj_group = QGroupBox("IMAGE & SENSOR")
        adj_layout = QVBoxLayout(adj_group)
        adj_layout.setSpacing(4)
        for lbl_txt, attr_name, rng, val in [
            ("Brightness", "slider_bright", (-100, 100), 0),
            ("Contrast", "slider_contrast", (5, 20), 10),
            ("Saturation", "slider_saturation", (0, 25), 10),
            ("Bokeh Blur Intensity", "slider_blur", (15, 65), 35),
            ("Digital Zoom", "slider_zoom", (10, 40), 10),
        ]:
            adj_layout.addWidget(QLabel(lbl_txt))
            sl = QSlider(Qt.Horizontal)
            sl.setRange(rng[0], rng[1])
            sl.setValue(val)
            sl.valueChanged.connect(self._on_adjustments_changed)
            setattr(self, attr_name, sl)
            adj_layout.addWidget(sl)

        trans_row = QHBoxLayout()
        self.chk_flip_h = QCheckBox("Mirror")
        self.chk_flip_h.toggled.connect(self._on_adjustments_changed)
        self.chk_flip_v = QCheckBox("Flip V")
        self.chk_flip_v.toggled.connect(self._on_adjustments_changed)
        self.combo_rot = self._fit_combo(QComboBox())
        self.combo_rot.addItems(["0°", "90° CW", "180°", "270° CCW"])
        self.combo_rot.currentIndexChanged.connect(self._on_adjustments_changed)
        trans_row.addWidget(self.chk_flip_h)
        trans_row.addWidget(self.chk_flip_v)
        trans_row.addWidget(self.combo_rot, 1)
        adj_layout.addLayout(trans_row)
        lay_fx.addWidget(adj_group)
        lay_fx.addStretch()
        self.main_tabs.addTab(tab_fx, "Color & FX")

        # --- TAB 4: AUDIO & SYSTEM ---
        tab_aud, lay_aud = self._make_scroll_tab()
        audio_group = QGroupBox("MICROPHONE & AUDIO RECEIVER")
        audio_layout = QVBoxLayout(audio_group)
        audio_layout.setSpacing(6)

        dev_row = QHBoxLayout()
        dev_row.addWidget(QLabel("Output:"))
        self.combo_audio_dev = self._fit_combo(QComboBox())
        self._populate_audio_devices()
        self.combo_audio_dev.currentIndexChanged.connect(self._on_audio_device_changed)
        dev_row.addWidget(self.combo_audio_dev, 1)
        audio_layout.addLayout(dev_row)

        vmic_row = QHBoxLayout()
        self.lbl_vmic_status = QLabel("Virtual Mic: Checking...")
        self.lbl_vmic_status.setStyleSheet("color: #94a3b8; font-size: 11px;")
        self.btn_route_vmic = QPushButton("Auto-Route VB-Cable")
        self.btn_route_vmic.setFixedWidth(135)
        self.btn_route_vmic.clicked.connect(self._auto_route_virtual_mic)
        vmic_row.addWidget(self.lbl_vmic_status, 1)
        vmic_row.addWidget(self.btn_route_vmic)
        audio_layout.addLayout(vmic_row)
        self._refresh_virtual_mic_status()

        vu_row = QHBoxLayout()
        vu_row.addWidget(QLabel("VU:"))
        self.bar_vu = QProgressBar()
        self.bar_vu.setRange(0, 100)
        self.bar_vu.setValue(0)
        self.bar_vu.setTextVisible(False)
        vu_row.addWidget(self.bar_vu)
        audio_layout.addLayout(vu_row)

        self.chk_noise_gate = QCheckBox("Adaptive Noise Gate (Cuts Hum)")
        self.chk_noise_gate.setChecked(True)
        self.chk_noise_gate.toggled.connect(self._on_noise_gate_toggled)
        audio_layout.addWidget(self.chk_noise_gate)

        self.chk_limiter = QCheckBox("Broadcast Peak Limiter")
        self.chk_limiter.setChecked(True)
        self.chk_limiter.toggled.connect(self._on_limiter_toggled)
        audio_layout.addWidget(self.chk_limiter)

        vol_row = QHBoxLayout()
        self.btn_audio_mute = QPushButton("Mute Mic")
        self.btn_audio_mute.setFixedWidth(80)
        self.btn_audio_mute.clicked.connect(self._toggle_audio_mute)
        vol_row.addWidget(self.btn_audio_mute)
        vol_row.addWidget(QLabel("Vol:"))
        self.slider_audio_vol = QSlider(Qt.Horizontal)
        self.slider_audio_vol.setRange(0, 200)
        self.slider_audio_vol.setValue(100)
        self.slider_audio_vol.valueChanged.connect(self._on_audio_volume_changed)
        vol_row.addWidget(self.slider_audio_vol)
        audio_layout.addLayout(vol_row)
        lay_aud.addWidget(audio_group)

        sys_group = QGroupBox("SYSTEM & TRAY")
        sys_layout = QVBoxLayout(sys_group)
        self.chk_start_minimized = QCheckBox("Start Minimized to System Tray")
        self.chk_win_startup = QCheckBox("Launch Automatically on Windows Startup")
        self.chk_win_startup.toggled.connect(self._toggle_windows_startup)
        sys_layout.addWidget(self.chk_start_minimized)
        sys_layout.addWidget(self.chk_win_startup)
        lay_aud.addWidget(sys_group)
        lay_aud.addStretch()
        self.main_tabs.addTab(tab_aud, "Audio & Sys")

        sidebar_root.addWidget(self.main_tabs, 1)

        # --- PINNED BROADCAST ACTION DOCK (Always Visible!) ---
        dock_group = QGroupBox("BROADCAST & RECORDING")
        dock_layout = QVBoxLayout(dock_group)
        dock_layout.setSpacing(6)

        vcam_cfg_layout = QHBoxLayout()
        self.combo_res = self._fit_combo(QComboBox())
        self.combo_res.addItems(["1920x1080 (1080p FHD)", "1280x720 (720p HD)", "2560x1440 (2K QHD)", "3840x2160 (4K UHD)"])
        self.combo_fps = self._fit_combo(QComboBox())
        self.combo_fps.addItems(["30 FPS (Standard)", "60 FPS (Ultra Fluid)"])
        vcam_cfg_layout.addWidget(self.combo_res, 1)
        vcam_cfg_layout.addWidget(self.combo_fps, 1)
        dock_layout.addLayout(vcam_cfg_layout)

        self.btn_toggle_vcam = QPushButton("START VIRTUAL CAMERA")
        self.btn_toggle_vcam.setObjectName("btn_vcam_inactive")
        self.btn_toggle_vcam.setFixedHeight(38)
        self.btn_toggle_vcam.clicked.connect(self._toggle_virtual_camera)
        dock_layout.addWidget(self.btn_toggle_vcam)

        tools_layout = QHBoxLayout()
        self.btn_record = QPushButton("● REC MP4")
        self.btn_record.clicked.connect(self._toggle_recording)
        self.btn_snapshot = QPushButton("📷 Snap")
        self.btn_snapshot.clicked.connect(self._take_snapshot)
        self.btn_folder = QPushButton("📁 Gallery")
        self.btn_folder.clicked.connect(self._open_recordings_folder)
        tools_layout.addWidget(self.btn_record)
        tools_layout.addWidget(self.btn_snapshot)
        tools_layout.addWidget(self.btn_folder)
        dock_layout.addLayout(tools_layout)

        sidebar_root.addWidget(dock_group)
        splitter.addWidget(sidebar)

        # Center / Right Viewport Area
        viewport_container = QFrame()
        viewport_container.setObjectName("viewport_container")
        vp_layout = QVBoxLayout(viewport_container)
        vp_layout.setContentsMargins(14, 14, 14, 14)

        # Top HUD Status Bar
        hud_bar = QHBoxLayout()
        self.lbl_stream_status = QLabel("STATUS: STANDBY")
        self.lbl_stream_status.setStyleSheet("color: #00f2fe; font-weight: bold; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #1f2533;")
        
        self.lbl_vcam_badge = QLabel("VIRTUAL CAM: OFF")
        self.lbl_vcam_badge.setStyleSheet("color: #64748b; font-weight: bold; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #1f2533;")

        self.lbl_telemetry = QLabel("PHONE: -- | 🔋 --%")
        self.lbl_telemetry.setStyleSheet("color: #00ff88; font-weight: bold; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #1f2533;")

        self.lbl_metrics = QLabel("FPS: 0.0 | RES: --x-- | MIC: -60 dB")
        self.lbl_metrics.setStyleSheet("color: #94a3b8; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #1f2533;")

        self.btn_quick_rotate = QPushButton("↻ 90°")
        self.btn_quick_rotate.setFixedWidth(60)
        self.btn_quick_rotate.setToolTip("Quick Rotate 90°")
        self.btn_quick_rotate.clicked.connect(lambda: self.combo_rot.setCurrentIndex((self.combo_rot.currentIndex() + 1) % 4))

        hud_bar.addWidget(self.lbl_stream_status)
        hud_bar.addWidget(self.lbl_vcam_badge)
        hud_bar.addWidget(self.lbl_telemetry)
        hud_bar.addStretch()
        hud_bar.addWidget(self.btn_quick_rotate)
        hud_bar.addWidget(self.lbl_metrics)
        vp_layout.addLayout(hud_bar)

        # Video Display
        self.lbl_video = QLabel()
        self.lbl_video.setAlignment(Qt.AlignCenter)
        self.lbl_video.setStyleSheet("background: #050608; border: 1px solid #171b26; border-radius: 8px;")
        self.lbl_video.setMinimumSize(640, 480)
        self.lbl_video.setToolTip("Tip: Double-click to open/close Clean Fullscreen Monitor")
        self.lbl_video.mouseDoubleClickEvent = self._toggle_fullscreen_preview
        vp_layout.addWidget(self.lbl_video, 1)

        splitter.addWidget(viewport_container)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)

    def _create_mobile_web_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        lbl_instruct = QLabel("1. Scan QR with Phone (Chrome / Safari)\n2. Tap 'Allow Camera & Mic' to stream instantly!")
        lbl_instruct.setStyleSheet("color: #cbd5e1; font-weight: 500;")
        layout.addWidget(lbl_instruct)

        self.lbl_qr = QLabel()
        self.lbl_qr.setAlignment(Qt.AlignCenter)
        self.lbl_qr.setFixedSize(160, 160)
        self.lbl_qr.setStyleSheet("background: #171b26; border-radius: 8px; border: 1px solid #283145;")
        
        qr_center = QHBoxLayout()
        qr_center.addStretch()
        qr_center.addWidget(self.lbl_qr)
        qr_center.addStretch()
        layout.addLayout(qr_center)

        self.txt_url = QLineEdit()
        self.txt_url.setReadOnly(True)
        layout.addWidget(self.txt_url)

        btn_copy = QPushButton("Copy Mobile URL")
        btn_copy.clicked.connect(self._copy_url)
        layout.addWidget(btn_copy)
        layout.addStretch()
        return tab

    def _create_teleprompter_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        layout.addWidget(QLabel("Edit script on PC & sync live to Phone Teleprompter:"))
        self.txt_prompter = QTextEdit()
        self.txt_prompter.setPlaceholderText("Paste or type your presentation script here...")
        self.txt_prompter.setStyleSheet("background: #171b26; border: 1px solid #283145; border-radius: 6px; padding: 6px; color: #f8fafc;")
        self.txt_prompter.setFixedHeight(95)
        layout.addWidget(self.txt_prompter)

        ctrl_row = QHBoxLayout()
        ctrl_row.addWidget(QLabel("Speed:"))
        self.slider_prompter_speed = QSlider(Qt.Horizontal)
        self.slider_prompter_speed.setRange(1, 5)
        self.slider_prompter_speed.setValue(2)
        ctrl_row.addWidget(self.slider_prompter_speed)

        ctrl_row.addWidget(QLabel("Size:"))
        self.slider_prompter_size = QSlider(Qt.Horizontal)
        self.slider_prompter_size.setRange(14, 34)
        self.slider_prompter_size.setValue(18)
        ctrl_row.addWidget(self.slider_prompter_size)
        layout.addLayout(ctrl_row)

        btn_row = QHBoxLayout()
        btn_push = QPushButton("📲 Push & Open on Phone")
        btn_push.setObjectName("btn_primary")
        btn_push.clicked.connect(lambda: self._push_teleprompter_to_phone(open_overlay=True))
        self.btn_prompter_play = QPushButton("▶ Scroll / Pause")
        self.btn_prompter_play.clicked.connect(self._toggle_phone_prompter_play)
        btn_row.addWidget(btn_push)
        btn_row.addWidget(self.btn_prompter_play)
        layout.addLayout(btn_row)
        self._prompter_playing_state = False
        return tab

    def _setup_hotkeys(self):
        QShortcut(QKeySequence("F1"), self, lambda: self._set_scene_mode("cam1"))
        QShortcut(QKeySequence("F2"), self, lambda: self._set_scene_mode("cam2"))
        QShortcut(QKeySequence("F3"), self, lambda: self._set_scene_mode("pip"))
        QShortcut(QKeySequence("F4"), self, lambda: self._set_scene_mode("split"))
        QShortcut(QKeySequence("F5"), self, self._take_snapshot)
        QShortcut(QKeySequence("F6"), self, self._toggle_recording)
        QShortcut(QKeySequence("F7"), self, self._toggle_audio_mute)
        QShortcut(QKeySequence("F8"), self, self._toggle_virtual_camera)

    def _create_droidcam_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        layout.addWidget(QLabel("Connect to Phone App (DroidCam / IP Webcam):"))

        ip_layout = QHBoxLayout()
        ip_layout.addWidget(QLabel("Phone IP:"))
        self.txt_phone_ip = QLineEdit("192.168.10.")
        ip_layout.addWidget(self.txt_phone_ip)
        layout.addLayout(ip_layout)

        port_layout = QHBoxLayout()
        port_layout.addWidget(QLabel("Port:"))
        self.txt_phone_port = QLineEdit("4747")
        port_layout.addWidget(self.txt_phone_port)
        layout.addLayout(port_layout)

        self.btn_connect_ip = QPushButton("CONNECT IP FEED")
        self.btn_connect_ip.setObjectName("btn_primary")
        self.btn_connect_ip.setFixedHeight(36)
        self.btn_connect_ip.clicked.connect(self._connect_ip_stream)
        layout.addWidget(self.btn_connect_ip)

        scan_box = QGroupBox("AUTO-DISCOVER PHONES ON WI-FI")
        scan_layout = QVBoxLayout(scan_box)
        self.btn_scan = QPushButton("🔍 Scan Wi-Fi Network for Cams")
        self.btn_scan.clicked.connect(self._scan_network)
        scan_layout.addWidget(self.btn_scan)

        self.combo_discovered = QComboBox()
        self.combo_discovered.addItem("No phones found yet")
        self.combo_discovered.currentIndexChanged.connect(self._on_discovered_selected)
        scan_layout.addWidget(self.combo_discovered)
        layout.addWidget(scan_box)

        layout.addStretch()
        return tab

    def _create_teleprompter_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        layout.addWidget(QLabel("Edit script on PC & sync live to Phone Teleprompter:"))
        self.txt_prompter = QTextEdit()
        self.txt_prompter.setPlaceholderText("Paste or type your presentation script here...")
        self.txt_prompter.setStyleSheet("background: #171b26; border: 1px solid #283145; border-radius: 6px; padding: 6px; color: #f8fafc;")
        self.txt_prompter.setFixedHeight(95)
        layout.addWidget(self.txt_prompter)

        ctrl_row = QHBoxLayout()
        ctrl_row.addWidget(QLabel("Speed:"))
        self.slider_prompter_speed = QSlider(Qt.Horizontal)
        self.slider_prompter_speed.setRange(1, 5)
        self.slider_prompter_speed.setValue(2)
        ctrl_row.addWidget(self.slider_prompter_speed)

        ctrl_row.addWidget(QLabel("Size:"))
        self.slider_prompter_size = QSlider(Qt.Horizontal)
        self.slider_prompter_size.setRange(14, 34)
        self.slider_prompter_size.setValue(18)
        ctrl_row.addWidget(self.slider_prompter_size)
        layout.addLayout(ctrl_row)

        btn_row = QHBoxLayout()
        btn_push = QPushButton("📲 Push & Open on Phone")
        btn_push.setObjectName("btn_primary")
        btn_push.clicked.connect(lambda: self._push_teleprompter_to_phone(open_overlay=True))
        self.btn_prompter_play = QPushButton("▶ Scroll / Pause")
        self.btn_prompter_play.clicked.connect(self._toggle_phone_prompter_play)
        btn_row.addWidget(btn_push)
        btn_row.addWidget(self.btn_prompter_play)
        layout.addLayout(btn_row)
        self._prompter_playing_state = False
        return tab

    def _setup_hotkeys(self):
        QShortcut(QKeySequence("F1"), self, lambda: self._set_scene_mode("cam1"))
        QShortcut(QKeySequence("F2"), self, lambda: self._set_scene_mode("cam2"))
        QShortcut(QKeySequence("F3"), self, lambda: self._set_scene_mode("pip"))
        QShortcut(QKeySequence("F4"), self, lambda: self._set_scene_mode("split"))
        QShortcut(QKeySequence("F5"), self, self._take_snapshot)
        QShortcut(QKeySequence("F6"), self, self._toggle_recording)
        QShortcut(QKeySequence("F7"), self, self._toggle_audio_mute)
        QShortcut(QKeySequence("F8"), self, self._toggle_virtual_camera)

    def _create_usb_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)

        layout.addWidget(QLabel("Zero-Latency USB Connection (ADB):"))

        self.lbl_adb_status = QLabel("Checking USB devices...")
        self.lbl_adb_status.setStyleSheet("color: #8892b0;")
        layout.addWidget(self.lbl_adb_status)

        self.btn_refresh_usb = QPushButton("Scan USB Devices")
        self.btn_refresh_usb.clicked.connect(self._scan_usb_devices)
        layout.addWidget(self.btn_refresh_usb)

        self.btn_reverse_usb = QPushButton("⚡ Tether Zero-Install Browser via USB (Port 8080)")
        self.btn_reverse_usb.setObjectName("btn_primary")
        self.btn_reverse_usb.clicked.connect(self._tether_browser_usb)
        layout.addWidget(self.btn_reverse_usb)

        self.btn_forward_usb = QPushButton("Tether DroidCam via USB (Port 4747)")
        self.btn_forward_usb.clicked.connect(self._tether_usb)
        layout.addWidget(self.btn_forward_usb)

        layout.addStretch()
        return tab

    def _create_teleprompter_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)

        layout.addWidget(QLabel("Edit script on PC & sync live to Phone Teleprompter:"))
        self.txt_prompter = QTextEdit()
        self.txt_prompter.setPlaceholderText("Paste or type your presentation script here...")
        self.txt_prompter.setStyleSheet("background: #171b26; border: 1px solid #283145; border-radius: 6px; padding: 6px; color: #f8fafc;")
        self.txt_prompter.setFixedHeight(95)
        layout.addWidget(self.txt_prompter)

        ctrl_row = QHBoxLayout()
        ctrl_row.addWidget(QLabel("Speed:"))
        self.slider_prompter_speed = QSlider(Qt.Horizontal)
        self.slider_prompter_speed.setRange(1, 5)
        self.slider_prompter_speed.setValue(2)
        ctrl_row.addWidget(self.slider_prompter_speed)

        ctrl_row.addWidget(QLabel("Size:"))
        self.slider_prompter_size = QSlider(Qt.Horizontal)
        self.slider_prompter_size.setRange(14, 34)
        self.slider_prompter_size.setValue(18)
        ctrl_row.addWidget(self.slider_prompter_size)
        layout.addLayout(ctrl_row)

        btn_row = QHBoxLayout()
        btn_push = QPushButton("📲 Push & Open on Phone")
        btn_push.setObjectName("btn_primary")
        btn_push.clicked.connect(lambda: self._push_teleprompter_to_phone(open_overlay=True))
        self.btn_prompter_play = QPushButton("▶ Scroll / Pause")
        self.btn_prompter_play.clicked.connect(self._toggle_phone_prompter_play)
        btn_row.addWidget(btn_push)
        btn_row.addWidget(self.btn_prompter_play)
        layout.addLayout(btn_row)
        self._prompter_playing_state = False
        return tab

    def _setup_hotkeys(self):
        QShortcut(QKeySequence("F1"), self, lambda: self._set_scene_mode("cam1"))
        QShortcut(QKeySequence("F2"), self, lambda: self._set_scene_mode("cam2"))
        QShortcut(QKeySequence("F3"), self, lambda: self._set_scene_mode("pip"))
        QShortcut(QKeySequence("F4"), self, lambda: self._set_scene_mode("split"))
        QShortcut(QKeySequence("F5"), self, self._take_snapshot)
        QShortcut(QKeySequence("F6"), self, self._toggle_recording)
        QShortcut(QKeySequence("F7"), self, self._toggle_audio_mute)
        QShortcut(QKeySequence("F8"), self, self._toggle_virtual_camera)

    def _setup_tray(self):
        base_dir = getattr(sys, '_MEIPASS', os.path.dirname(__file__))
        icon = QIcon()
        for rel in (os.path.join("assets", "icon.ico"), os.path.join("assets", "icon.png")):
            cand = os.path.join(base_dir, rel)
            if os.path.isfile(cand):
                icon = QIcon(cand)
                if not icon.isNull():
                    self.setWindowIcon(icon)
                    break
        if icon.isNull():
            icon = self.windowIcon()
        if icon.isNull():
            from PySide6.QtGui import QPainter, QPolygon
            from PySide6.QtCore import QPoint
            pix = QPixmap(32, 32)
            pix.fill(Qt.transparent)
            p = QPainter(pix)
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor("#00f2fe"))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(4, 8, 18, 16, 3, 3)
            poly = QPolygon([QPoint(22, 11), QPoint(28, 7), QPoint(28, 25), QPoint(22, 21)])
            p.drawPolygon(poly)
            p.end()
            icon = QIcon(pix)
            self.setWindowIcon(icon)

        self.tray = QSystemTrayIcon(self)
        self.tray.setIcon(icon)
        menu = QMenu()
        action_show = menu.addAction("Show OpenCam Studio")
        action_show.triggered.connect(self.showNormal)
        action_quit = menu.addAction("Exit")
        action_quit.triggered.connect(self.close)
        self.tray.setContextMenu(menu)
        self.tray.show()

    def _populate_audio_devices(self):
        devices = AudioEngine.get_output_devices()
        self.combo_audio_dev.clear()
        for d in devices:
            self.combo_audio_dev.addItem(d['name'], d['id'])
        if len(devices) > 0:
            self.audio.start(devices[0]['id'])

    def _on_audio_device_changed(self):
        dev_id = self.combo_audio_dev.currentData()
        if dev_id is not None:
            self.audio.start(dev_id)

    def _toggle_audio_mute(self):
        self.audio.muted = not self.audio.muted
        if self.audio.muted:
            self.btn_audio_mute.setText("Unmute")
            self.btn_audio_mute.setStyleSheet("background: #ff4757; color: white;")
        else:
            self.btn_audio_mute.setText("Mute Mic")
            self.btn_audio_mute.setStyleSheet("")

    def _on_audio_volume_changed(self):
        vol = self.slider_audio_vol.value() / 100.0
        self.audio.volume = vol

    def _on_noise_gate_toggled(self):
        self.audio.noise_gate_enabled = self.chk_noise_gate.isChecked()

    def _on_limiter_toggled(self):
        self.audio.limiter_enabled = self.chk_limiter.isChecked()

    def _toggle_fullscreen_preview(self, event=None):
        if not self.popout_window:
            self.popout_window = QWidget()
            self.popout_window.setWindowTitle("OpenCam Studio - Clean Monitor (ESC / Double-click to exit)")
            self.popout_window.setStyleSheet("background-color: #000;")
            pop_layout = QVBoxLayout(self.popout_window)
            pop_layout.setContentsMargins(0, 0, 0, 0)
            self.lbl_popout_video = QLabel()
            self.lbl_popout_video.setAlignment(Qt.AlignCenter)
            self.lbl_popout_video.setStyleSheet("background-color: #000;")
            pop_layout.addWidget(self.lbl_popout_video)
            
            def on_key(e):
                if e.key() == Qt.Key_Escape or e.key() == Qt.Key_F11:
                    self.popout_window.close()
            self.popout_window.keyPressEvent = on_key
            self.popout_window.mouseDoubleClickEvent = lambda e: self.popout_window.close()
            self.popout_window.resize(1280, 720)
            self.popout_window.show()
        else:
            if self.popout_window.isVisible():
                self.popout_window.close()
            else:
                self.popout_window.show()

    def _init_mobile_server(self):
        self.server = MobileServer(
            port=8080,
            on_frame_callback=self.engine.push_websocket_frame,
            on_raw_frame_callback=self.engine.push_raw_frame,
            on_audio_callback=self.audio.push_audio_chunk,
            on_client_status=self._on_client_status,
            on_telemetry_callback=self._on_telemetry_received
        )
        self.server.start(use_ssl=True)
        url = self.server.get_url(local=False)
        self.txt_url.setText(url)
        self._load_qr_code(url)
        self.engine.start_websocket_feed()

    def _load_qr_code(self, url):
        import qrcode
        qr = qrcode.QRCode(box_size=4, border=1)
        qr.add_data(url)
        qr.make(fit=True)
        img = qr.make_image(fill_color="#00f2fe", back_color="#171b26").convert("RGB")
        data = img.tobytes("raw", "RGB")
        qim = QImage(data, img.size[0], img.size[1], QImage.Format_RGB888)
        self.lbl_qr.setPixmap(QPixmap.fromImage(qim).scaled(150, 150, Qt.KeepAspectRatio))

    def _copy_url(self):
        cb = QApplication.clipboard()
        cb.setText(self.txt_url.text())
        QMessageBox.information(self, "Copied", "Mobile URL copied!\nOpen it in Chrome or Safari on your phone.")

    def _scan_network(self):
        self.btn_scan.setText("Scanning Wi-Fi Subnet...")
        self.btn_scan.setEnabled(False)
        QApplication.processEvents()

        cams = NetworkScanner.scan_for_cams()
        self.combo_discovered.clear()
        if cams:
            for c in cams:
                self.combo_discovered.addItem(f"{c['type']}: {c['ip']}:{c['port']}", c)
            self.btn_scan.setText(f"Found {len(cams)} Camera(s)!")
        else:
            self.combo_discovered.addItem("No active phone cams found on Wi-Fi")
            self.btn_scan.setText("Scan Complete (0 Found)")

        self.btn_scan.setEnabled(True)

    def _on_discovered_selected(self):
        data = self.combo_discovered.currentData()
        if data and isinstance(data, dict):
            self.txt_phone_ip.setText(data['ip'])
            self.txt_phone_port.setText(str(data['port']))

    def _scan_usb_devices(self):
        if not self.adb.is_available():
            self.lbl_adb_status.setText("ADB not found on PATH. Install Android platform-tools.")
            return
        devs = self.adb.list_devices()
        if devs:
            self.lbl_adb_status.setText(f"Found {len(devs)} USB Device(s): {', '.join(devs)}")
            self.lbl_adb_status.setStyleSheet("color: #00ff88;")
        else:
            self.lbl_adb_status.setText("No USB devices detected. Enable USB Debugging on phone.")
            self.lbl_adb_status.setStyleSheet("color: #ff9f43;")

    def _tether_usb(self):
        success, msg = self.adb.setup_port_forward(local_port=4747, remote_port=4747)
        if success:
            QMessageBox.information(self, "USB Tethered", f"{msg}\n\nNow open DroidCam on your phone, then go to 'DroidCam / IP' tab and connect to 127.0.0.1:4747!")
            self.txt_phone_ip.setText("127.0.0.1")
            self.txt_phone_port.setText("4747")
            self.tabs.setCurrentIndex(1)
        else:
            QMessageBox.warning(self, "USB Error", f"Failed to forward port: {msg}")

    def _tether_browser_usb(self):
        success, msg = self.adb.setup_reverse_forward(remote_port=8080, local_port=8080)
        if success:
            QMessageBox.information(
                self, 
                "USB Browser Mode Tethered", 
                f"{msg}\n\nYour phone is now connected via USB!\n\n"
                "1. Make sure USB Debugging is enabled on your phone.\n"
                "2. Open Chrome or Safari on your phone.\n"
                "3. Navigate to: https://localhost:8080\n\n"
                "You can now stream with zero Wi-Fi stutter and ultra-low latency!"
            )
            self.tabs.setCurrentIndex(0)
        else:
            QMessageBox.warning(self, "USB Error", f"Failed to reverse forward port: {msg}\nEnsure phone is connected with USB Debugging enabled.")

    def _choose_chroma_bg(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Select Background Image", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if filename:
            self.chroma_bg_path = filename
            basename = os.path.basename(filename)
            self.lbl_chroma_path.setText(f"BG: {basename}")
            self._on_adjustments_changed()

    def _reset_chroma_bg(self):
        self.chroma_bg_path = None
        self.lbl_chroma_path.setText("BG: Default Slate")
        self._on_adjustments_changed()

    def _choose_watermark_logo(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Select Channel Logo or Watermark", "", "Images (*.png *.webp *.jpg *.jpeg)")
        if filename:
            self.watermark_path = filename
            basename = os.path.basename(filename)
            self.lbl_logo_path.setText(f"Logo: {basename}")
            self._on_adjustments_changed()

    def _reset_watermark_logo(self):
        self.watermark_path = None
        self.lbl_logo_path.setText("Logo: None")
        self._on_adjustments_changed()

    def _connect_ip_stream(self):
        ip = self.txt_phone_ip.text().strip()
        port = self.txt_phone_port.text().strip()
        
        if port == "4747":
            url = f"http://{ip}:{port}/mjpegfeed"
        else:
            url = f"http://{ip}:{port}/video"
            
        self.lbl_stream_status.setText(f"CONNECTING TO {ip}:{port}...")
        self.engine.start_url_capture(url)

    def _on_client_status(self, status, count, cam_id="cam1"):
        if count > 0:
            self.lbl_stream_status.setText(f"STATUS: PHONE CONNECTED ({count})")
            self.lbl_stream_status.setStyleSheet("color: #00ff88; font-weight: bold; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #00ff88;")
        else:
            self.lbl_stream_status.setText("STATUS: STANDBY")
            self.lbl_stream_status.setStyleSheet("color: #00f2fe; font-weight: bold; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #1f2533;")
            self.lbl_telemetry.setText("PHONE: -- | 🔋 --%")
            if self.engine.source_type == "websocket":
                self.engine.clear_frame(cam_id=cam_id)

    def _on_telemetry_received(self, data):
        bat = data.get("battery", "--")
        chg = "⚡" if data.get("charging") else ""
        lens = data.get("lens", "Camera")
        self.lbl_telemetry.setText(f"PHONE: {lens} | 🔋 {bat}%{chg}")
        caps = data.get("capabilities")
        if isinstance(caps, dict):
            if "zoom" in caps:
                z = caps["zoom"]
                self.slider_hw_zoom.blockSignals(True)
                self.slider_hw_zoom.setRange(int(z.get("min", 1) * 10), int(z.get("max", 5) * 10))
                self.slider_hw_zoom.blockSignals(False)
            if "exposure" in caps:
                ev = caps["exposure"]
                self.slider_hw_exposure.blockSignals(True)
                self.slider_hw_exposure.setRange(int(ev.get("min", -2) * 10), int(ev.get("max", 2) * 10))
                self.slider_hw_exposure.blockSignals(False)

    def _remote_toggle_torch(self):
        if self.server:
            self.server.send_remote_command({"cmd": "toggle_torch"})

    def _remote_switch_camera(self):
        if self.server:
            self.server.send_remote_command({"cmd": "switch_camera"})

    def _remote_toggle_focus(self):
        if self.server:
            mode = "manual" if self.btn_remote_focus.isChecked() else "continuous"
            self.btn_remote_focus.setText("🔒 AF Locked" if mode == "manual" else "🎯 AF Lock")
            self.server.send_remote_command({"cmd": "set_focus_mode", "value": mode})

    def _remote_set_zoom(self):
        if self.server:
            self.server.send_remote_command({"cmd": "set_zoom", "value": self.slider_hw_zoom.value() / 10.0})

    def _remote_set_exposure(self):
        if self.server:
            self.server.send_remote_command({"cmd": "set_exposure", "value": self.slider_hw_exposure.value() / 10.0})

    def _push_teleprompter_to_phone(self, open_overlay=True):
        if self.server:
            self.server.send_remote_command({
                "cmd": "prompter_sync",
                "open": open_overlay,
                "text": self.txt_prompter.toPlainText(),
                "speed": self.slider_prompter_speed.value(),
                "fontSize": self.slider_prompter_size.value()
            })

    def _toggle_phone_prompter_play(self):
        self._prompter_playing_state = not getattr(self, "_prompter_playing_state", False)
        self.btn_prompter_play.setText("⏸ Pause Scroll" if self._prompter_playing_state else "▶ Scroll / Pause")
        if self.server:
            self.server.send_remote_command({
                "cmd": "prompter_sync",
                "open": True,
                "playing": self._prompter_playing_state,
                "speed": self.slider_prompter_speed.value(),
                "fontSize": self.slider_prompter_size.value()
            })

    def _set_scene_mode(self, mode):
        self.engine.set_adjustments(scene_mode=mode)
        btn_map = {
            "cam1": self.btn_scene_cam1,
            "cam2": self.btn_scene_cam2,
            "pip": self.btn_scene_pip,
            "split": self.btn_scene_split
        }
        for k, btn in btn_map.items():
            if k == mode:
                btn.setStyleSheet("background: #00f2fe; color: #04101d; font-weight: bold;")
            else:
                btn.setStyleSheet("")

    def _toggle_local_cam2(self, checked):
        if checked:
            ok = self.engine.start_local_cam2(0)
            if not ok:
                self.chk_local_cam2.setChecked(False)
                QMessageBox.warning(self, "Webcam Not Found", "Could not open PC Webcam #0 for Cam 2.")
        else:
            self.engine.stop_local_cam2()

    def _choose_ai_bg(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Select AI Virtual Background", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if filename:
            self.ai_bg_path = filename
            self.combo_ai_bg.setCurrentIndex(2) # AI Custom Image
            self._on_adjustments_changed()

    def _choose_lut_file(self):
        filename, _ = QFileDialog.getOpenFileName(self, "Select 3D .cube LUT", "", "CUBE LUT Files (*.cube)")
        if filename:
            self.lut_path = filename
            self.combo_lut.setCurrentIndex(4) # Custom .cube File
            self._on_adjustments_changed()

    def _refresh_virtual_mic_status(self):
        found, _, name = AudioEngine.detect_virtual_mic_device()
        if found:
            self.lbl_vmic_status.setText(f"✅ Virtual Mic Ready: {name[:24]}")
            self.lbl_vmic_status.setStyleSheet("color: #00ff88; font-size: 11px; font-weight: bold;")
        else:
            self.lbl_vmic_status.setText("ℹ️ VB-Cable not found (Speaker Monitor)")
            self.lbl_vmic_status.setStyleSheet("color: #94a3b8; font-size: 11px;")

    def _auto_route_virtual_mic(self):
        found, dev_id, name = AudioEngine.detect_virtual_mic_device()
        if found:
            idx = self.combo_audio_dev.findData(dev_id)
            if idx >= 0:
                self.combo_audio_dev.setCurrentIndex(idx)
                QMessageBox.information(self, "Virtual Mic Routed", f"Audio output routed to {name}!\n\nIn Discord/Zoom/OBS, choose 'CABLE Output' as your Microphone.")
        else:
            QMessageBox.information(self, "VB-Cable Not Installed", "To use your phone's mic directly in Zoom/Discord, install free VB-Audio Virtual Cable (vb-audio.com/Cable) and click Auto-Route again.")

    def _toggle_windows_startup(self, enabled):
        try:
            import winreg
            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                if enabled:
                    target = f'"{sys.executable}" "{os.path.abspath(__file__)}"'
                    winreg.SetValueEx(key, "OpenCamStudioPro", 0, winreg.REG_SZ, target)
                else:
                    try:
                        winreg.DeleteValue(key, "OpenCamStudioPro")
                    except FileNotFoundError:
                        pass
        except Exception as e:
            print(f"Startup registry notice: {e}")

    def _apply_preset(self, idx):
        if idx == 1:
            # Zoom / Business Meeting
            self.combo_res.setCurrentText("1920x1080 (1080p FHD)")
            self.combo_fps.setCurrentIndex(0) # 30 FPS
            self.combo_filter.setCurrentIndex(2) # Beauty skin smooth
            self.chk_auto_framing.setChecked(False)
            self.chk_auto_wb.setChecked(True)
            self.chk_noise_gate.setChecked(True)
            self.chk_lt.setChecked(False)
            self.chk_chroma.setChecked(False)
        elif idx == 2:
            # Twitch & Gaming Stream
            self.combo_res.setCurrentText("1920x1080 (1080p FHD)")
            self.combo_fps.setCurrentIndex(1) # 60 FPS
            self.combo_filter.setCurrentIndex(3) # Crisp & sharp
            self.chk_auto_framing.setChecked(False)
            self.chk_auto_wb.setChecked(False)
            self.chk_lt.setChecked(True)
            self.combo_lt_theme.setCurrentIndex(0) # Cyber cyan
            self.chk_chroma.setChecked(False)
        elif idx == 3:
            # Cinematic Podcast
            self.combo_res.setCurrentText("2560x1440 (2K QHD)")
            self.combo_fps.setCurrentIndex(0) # 30 FPS
            self.combo_filter.setCurrentIndex(5) # Warm golden hour
            self.chk_auto_framing.setChecked(True)
            self.chk_auto_wb.setChecked(True)
            self.chk_lt.setChecked(True)
            self.combo_lt_theme.setCurrentIndex(1) # Studio gold
            self.chk_chroma.setChecked(False)
        elif idx == 4:
            # YouTube 4K Creator
            self.combo_res.setCurrentText("3840x2160 (4K UHD)")
            self.combo_fps.setCurrentIndex(1) # 60 FPS
            self.combo_filter.setCurrentIndex(3) # Crisp & sharp
            self.slider_saturation.setValue(13)
            self.slider_contrast.setValue(12)
            self.chk_auto_framing.setChecked(False)
            self.chk_auto_wb.setChecked(True)
            self.chk_lt.setChecked(True)
            self.combo_lt_theme.setCurrentIndex(0) # Cyber cyan
            self.chk_chroma.setChecked(False)
        elif idx == 5:
            # Moody Noir Film
            self.combo_res.setCurrentText("1920x1080 (1080p FHD)")
            self.combo_fps.setCurrentIndex(0) # 30 FPS
            self.combo_filter.setCurrentIndex(4) # Cinema Noir
            self.slider_contrast.setValue(14)
            self.chk_auto_framing.setChecked(False)
            self.chk_auto_wb.setChecked(False)
            self.chk_lt.setChecked(False)
            self.chk_chroma.setChecked(False)
        elif idx == 6:
            # Raw Pass-Through
            self.combo_fps.setCurrentIndex(0) # 30 FPS
            self.combo_filter.setCurrentIndex(0)
            self.slider_bright.setValue(0)
            self.slider_contrast.setValue(10)
            self.slider_saturation.setValue(10)
            self.chk_auto_framing.setChecked(False)
            self.chk_auto_wb.setChecked(False)
            self.chk_lt.setChecked(False)
            self.chk_chroma.setChecked(False)

        self._on_adjustments_changed()

    def _on_adjustments_changed(self):
        bright = self.slider_bright.value()
        contrast = self.slider_contrast.value() / 10.0
        sat = self.slider_saturation.value() / 10.0
        blur = self.slider_blur.value()
        zoom = self.slider_zoom.value() / 10.0
        flip_h = self.chk_flip_h.isChecked()
        flip_v = self.chk_flip_v.isChecked()
        
        rot_angles = [0, 90, 180, 270]
        rot = rot_angles[self.combo_rot.currentIndex()]
        
        filter_keys = ["none", "blur_bg", "beauty", "sharp", "grayscale", "warm", "cool"]
        active_filter = filter_keys[self.combo_filter.currentIndex()]

        grid_keys = ["none", "rule_of_thirds", "crosshair", "safe_zone"]
        active_grid = grid_keys[self.combo_grid.currentIndex()]

        lt_themes = ["cyber_cyan", "studio_gold", "crimson", "minimal_dark"]
        active_lt_theme = lt_themes[self.combo_lt_theme.currentIndex()]

        chroma_enabled = self.chk_chroma.isChecked()

        light_temps = ["warm", "daylight", "cool"]
        active_light_temp = light_temps[self.combo_light_temp.currentIndex()]

        wm_positions = ["top_right", "top_left", "bottom_right", "bottom_left"]
        active_wm_pos = wm_positions[self.combo_wm_pos.currentIndex()]

        ai_bg_modes = ["none", "blur", "image", "slate"]
        active_ai_bg = ai_bg_modes[self.combo_ai_bg.currentIndex()]

        lut_presets = ["none", "teal_orange", "kodak_warm", "matte_cinema", "custom"]
        active_lut = lut_presets[self.combo_lut.currentIndex()]

        self.engine.set_adjustments(
            brightness=bright,
            contrast=contrast,
            saturation=sat,
            blur_intensity=blur,
            zoom=zoom,
            flip_h=flip_h,
            flip_v=flip_v,
            rotation=rot,
            active_filter=active_filter,
            active_grid=active_grid,
            auto_framing=self.chk_auto_framing.isChecked(),
            auto_white_balance=self.chk_auto_wb.isChecked(),
            lower_third_enabled=self.chk_lt.isChecked(),
            lower_third_title=self.txt_lt_name.text(),
            lower_third_subtitle=self.txt_lt_sub.text(),
            lower_third_theme=active_lt_theme,
            chroma_key_enabled=chroma_enabled,
            chroma_bg_image=self.chroma_bg_path,
            chroma_tolerance=self.slider_chroma_tol.value(),
            studio_light_enabled=self.chk_studio_light.isChecked(),
            studio_light_intensity=self.slider_light_intensity.value(),
            studio_light_temp=active_light_temp,
            watermark_enabled=self.chk_watermark.isChecked(),
            watermark_path=self.watermark_path,
            watermark_position=active_wm_pos,
            watermark_opacity=self.slider_wm_opacity.value() / 100.0,
            watermark_scale=self.slider_wm_scale.value() / 100.0,
            tally_overlay_enabled=self.chk_tally.isChecked(),
            ai_bg_mode=active_ai_bg,
            ai_bg_image=self.ai_bg_path,
            lut_preset=active_lut,
            lut_path=self.lut_path,
            lut_intensity=self.slider_lut_intensity.value() / 100.0
        )

    def _toggle_virtual_camera(self):
        if not self.engine.vcam_active:
            res_str = self.combo_res.currentText().split()[0]
            w, h = map(int, res_str.split('x'))
            fps = 60 if "60" in self.combo_fps.currentText() else 30
            success = self.engine.start_virtual_camera(width=w, height=h, fps=fps, backend="obs")
            if success:
                self.timer.setInterval(16 if fps == 60 else 33)
                self.btn_toggle_vcam.setText("STOP VIRTUAL CAMERA")
                self.btn_toggle_vcam.setObjectName("btn_vcam_active")
                self.btn_toggle_vcam.setStyleSheet("background: #00f2fe; color: #04101d; font-weight: bold;")
                self.lbl_vcam_badge.setText(f"VIRTUAL CAM: ACTIVE ({fps} FPS)")
                self.lbl_vcam_badge.setStyleSheet("color: #00ff88; font-weight: bold; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #00ff88;")
            else:
                QMessageBox.critical(self, "Virtual Camera Error", "Failed to start OBS Virtual Camera.\nPlease ensure OBS Virtual Camera is registered.")
        else:
            self.engine.stop_virtual_camera()
            self.timer.setInterval(33)
            self.btn_toggle_vcam.setText("START VIRTUAL CAMERA")
            self.btn_toggle_vcam.setObjectName("btn_vcam_inactive")
            self.btn_toggle_vcam.setStyleSheet("")
            self.lbl_vcam_badge.setText("VIRTUAL CAM: OFF")
            self.lbl_vcam_badge.setStyleSheet("color: #64748b; font-weight: bold; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #1f2533;")

    def _toggle_recording(self):
        if not self.engine.is_recording:
            rec_dir = os.path.join(os.path.dirname(__file__), "recordings")
            os.makedirs(rec_dir, exist_ok=True)
            ts = time.strftime("%Y%m%d_%H%M%S")
            self.final_record_filename = os.path.join(rec_dir, f"OpenCam_{ts}.mp4")
            self.temp_video_filename = os.path.join(rec_dir, f"temp_v_{ts}.mp4")
            self.temp_audio_filename = os.path.join(rec_dir, f"temp_a_{ts}.wav")
            
            fps = 60 if hasattr(self, 'combo_fps') and "60" in self.combo_fps.currentText() else 30
            success, res = self.engine.start_recording(self.temp_video_filename, fps=fps)
            if success:
                self.audio.start_recording(self.temp_audio_filename)
                self.btn_record.setText("■ STOP REC")
                self.btn_record.setObjectName("btn_record_active")
                self.btn_record.setStyleSheet("background: #ff4757; color: white; font-weight: bold;")
            else:
                QMessageBox.warning(self, "Record Error", f"Could not start recording: {res}")
        else:
            video_saved, duration = self.engine.stop_recording()
            audio_saved = self.audio.stop_recording()
            
            self.btn_record.setText("● REC MP4")
            self.btn_record.setObjectName("")
            self.btn_record.setStyleSheet("")

            final_file = self.final_record_filename
            muxed = False

            has_audio = audio_saved and os.path.exists(audio_saved) and os.path.getsize(audio_saved) > 4000
            if video_saved and os.path.exists(video_saved):
                if has_audio:
                    try:
                        import subprocess
                        cmd = [
                            "ffmpeg", "-y",
                            "-i", video_saved,
                            "-i", audio_saved,
                            "-c:v", "copy",
                            "-c:a", "aac",
                            "-b:a", "192k",
                            "-shortest",
                            final_file
                        ]
                        res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=40)
                        if res.returncode == 0 and os.path.exists(final_file) and os.path.getsize(final_file) > 0:
                            muxed = True
                    except Exception as e:
                        print(f"FFmpeg muxing failed: {e}")
                        muxed = False

                if not muxed:
                    try:
                        if os.path.exists(final_file):
                            os.remove(final_file)
                        os.rename(video_saved, final_file)
                    except Exception:
                        final_file = video_saved

                if muxed:
                    try:
                        if os.path.exists(video_saved): os.remove(video_saved)
                        if audio_saved and os.path.exists(audio_saved): os.remove(audio_saved)
                    except Exception:
                        pass
                elif audio_saved and os.path.exists(audio_saved):
                    try:
                        os.remove(audio_saved)
                    except Exception:
                        pass

                audio_note = " (with Synced HD Audio)" if muxed else " (video only)"
                QMessageBox.information(self, "Recording Saved", f"Saved {duration:.1f}s video{audio_note} to:\n{final_file}")

    def _open_recordings_folder(self):
        rec_dir = os.path.join(os.path.dirname(__file__), "recordings")
        os.makedirs(rec_dir, exist_ok=True)
        os.startfile(rec_dir)

    def _take_snapshot(self):
        saved_file, err = self.engine.take_snapshot()
        if saved_file:
            self.shutter_flash_frames = 2
            base = os.path.basename(saved_file)
            self.lbl_stream_status.setText(f"📸 SNAPSHOT: {base}")
            self.lbl_stream_status.setStyleSheet("color: #00ff88; font-weight: bold; background: #12151c; padding: 6px 12px; border-radius: 6px; border: 1px solid #00ff88;")
        else:
            QMessageBox.warning(self, "Snapshot Error", err or "Failed to capture snapshot.")

    def _start_preview_timer(self):
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._update_preview)
        self.timer.start(33)

    def _update_preview(self):
        frame = self.engine.get_current_frame(for_preview=True)
        if frame is not None:
            h, w, ch = frame.shape
            bytes_per_line = ch * w
            rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            qimg = QImage(rgb_frame.data, w, h, bytes_per_line, QImage.Format_RGB888)
            pixmap = QPixmap.fromImage(qimg)

            # Shutter flash effect
            if self.shutter_flash_frames > 0:
                self.shutter_flash_frames -= 1
                painter = QPainter(pixmap)
                painter.fillRect(pixmap.rect(), QColor(255, 255, 255, 190))
                painter.end()

            scaled_pixmap = pixmap.scaled(self.lbl_video.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
            self.lbl_video.setPixmap(scaled_pixmap)

            fps = self.engine.fps_in
            db = self.audio.db_level
            mbps = self.server.get_bitrate_mbps() if self.server else 0.0
            rec_tag = f" | REC: {int(time.time() - self.engine.record_start_time)}s" if self.engine.is_recording else ""
            self.lbl_metrics.setText(f"FPS: {fps:.1f} | {w}x{h} | {mbps:.1f} Mbps | MIC: {db:.1f} dB{rec_tag}")

            if hasattr(self, 'popout_window') and self.popout_window and self.popout_window.isVisible() and self.lbl_popout_video:
                scaled_pop = pixmap.scaled(self.lbl_popout_video.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
                self.lbl_popout_video.setPixmap(scaled_pop)

        # Update Audio VU Meter
        vu_val = int(self.audio.vu_level * 100)
        self.bar_vu.setValue(vu_val)

    def _load_saved_settings(self):
        c = self.cfg
        self.txt_phone_ip.setText(c.get("ip", "192.168.10."))
        self.txt_phone_port.setText(c.get("port", "4747"))
        self.combo_res.setCurrentText(c.get("resolution", "1920x1080 (1080p FHD)"))
        self.combo_fps.setCurrentText(c.get("fps", "30 FPS (Standard)"))
        self.slider_bright.setValue(c.get("brightness", 0))
        self.slider_contrast.setValue(c.get("contrast", 10))
        self.slider_saturation.setValue(c.get("saturation", 10))
        self.slider_blur.setValue(c.get("blur", 35))
        self.slider_zoom.setValue(c.get("zoom", 10))
        self.chk_flip_h.setChecked(c.get("flip_h", False))
        self.chk_flip_v.setChecked(c.get("flip_v", False))
        self.combo_rot.setCurrentIndex(c.get("rotation", 0))
        self.combo_filter.setCurrentIndex(c.get("filter", 0))
        self.combo_grid.setCurrentIndex(c.get("grid", 0))
        self.chk_auto_framing.setChecked(c.get("auto_framing", False))
        self.chk_auto_wb.setChecked(c.get("auto_wb", False))
        self.slider_audio_vol.setValue(c.get("audio_volume", 100))
        self.chk_noise_gate.setChecked(c.get("noise_gate", True))
        self.chk_limiter.setChecked(c.get("limiter_enabled", True))
        self.chk_chroma.setChecked(c.get("chroma_key", False))
        self.slider_chroma_tol.setValue(c.get("chroma_tolerance", 40))
        bg_p = c.get("chroma_bg_path", "")
        if bg_p and os.path.isfile(bg_p):
            self.chroma_bg_path = bg_p
            self.lbl_chroma_path.setText(f"BG: {os.path.basename(bg_p)}")
        self.chk_lt.setChecked(c.get("lower_third_enabled", False))
        self.txt_lt_name.setText(c.get("lower_third_name", "YOUR NAME"))
        self.txt_lt_sub.setText(c.get("lower_third_sub", "Presenter / Specialist"))
        self.combo_lt_theme.setCurrentIndex(c.get("lower_third_theme", 0))

        # Soft Ring Light
        self.chk_studio_light.setChecked(c.get("studio_light_enabled", False))
        self.slider_light_intensity.setValue(c.get("studio_light_intensity", 40))
        temp_map = {"warm": 0, "daylight": 1, "cool": 2}
        self.combo_light_temp.setCurrentIndex(temp_map.get(c.get("studio_light_temp", "warm"), 0))

        # Channel Logo / Watermark
        self.chk_watermark.setChecked(c.get("watermark_enabled", False))
        self.combo_wm_pos.setCurrentIndex(c.get("watermark_position", 0))
        self.slider_wm_opacity.setValue(c.get("watermark_opacity", 85))
        self.slider_wm_scale.setValue(c.get("watermark_scale", 15))
        wm_p = c.get("watermark_path", "")
        if wm_p and os.path.isfile(wm_p):
            self.watermark_path = wm_p
            self.lbl_logo_path.setText(f"Logo: {os.path.basename(wm_p)}")

        # Broadcast Tally
        self.chk_tally.setChecked(c.get("tally_overlay_enabled", True))

        # AI Background & LUTs & Scene
        self.combo_ai_bg.setCurrentIndex(c.get("ai_bg_mode", 0))
        ai_bg_p = c.get("ai_bg_path", "")
        if ai_bg_p and os.path.isfile(ai_bg_p):
            self.ai_bg_path = ai_bg_p
        self.combo_lut.setCurrentIndex(c.get("lut_preset", 0))
        self.slider_lut_intensity.setValue(c.get("lut_intensity", 80))
        lut_p = c.get("lut_path", "")
        if lut_p and os.path.isfile(lut_p):
            self.lut_path = lut_p
        self._set_scene_mode(c.get("scene_mode", "cam1"))
        self.chk_start_minimized.setChecked(c.get("start_minimized", False))

    def _save_settings(self):
        c = {
            "ip": self.txt_phone_ip.text(),
            "port": self.txt_phone_port.text(),
            "resolution": self.combo_res.currentText(),
            "fps": self.combo_fps.currentText(),
            "brightness": self.slider_bright.value(),
            "contrast": self.slider_contrast.value(),
            "saturation": self.slider_saturation.value(),
            "blur": self.slider_blur.value(),
            "zoom": self.slider_zoom.value(),
            "flip_h": self.chk_flip_h.isChecked(),
            "flip_v": self.chk_flip_v.isChecked(),
            "rotation": self.combo_rot.currentIndex(),
            "filter": self.combo_filter.currentIndex(),
            "grid": self.combo_grid.currentIndex(),
            "auto_framing": self.chk_auto_framing.isChecked(),
            "auto_wb": self.chk_auto_wb.isChecked(),
            "audio_volume": self.slider_audio_vol.value(),
            "noise_gate": self.chk_noise_gate.isChecked(),
            "limiter_enabled": self.chk_limiter.isChecked(),
            "chroma_key": self.chk_chroma.isChecked(),
            "chroma_tolerance": self.slider_chroma_tol.value(),
            "chroma_bg_path": self.chroma_bg_path or "",
            "lower_third_enabled": self.chk_lt.isChecked(),
            "lower_third_name": self.txt_lt_name.text(),
            "lower_third_sub": self.txt_lt_sub.text(),
            "lower_third_theme": self.combo_lt_theme.currentIndex(),
            "studio_light_enabled": self.chk_studio_light.isChecked(),
            "studio_light_intensity": self.slider_light_intensity.value(),
            "studio_light_temp": ["warm", "daylight", "cool"][self.combo_light_temp.currentIndex()],
            "watermark_enabled": self.chk_watermark.isChecked(),
            "watermark_path": self.watermark_path or "",
            "watermark_position": self.combo_wm_pos.currentIndex(),
            "watermark_opacity": self.slider_wm_opacity.value(),
            "watermark_scale": self.slider_wm_scale.value(),
            "tally_overlay_enabled": self.chk_tally.isChecked(),
            "ai_bg_mode": self.combo_ai_bg.currentIndex(),
            "ai_bg_path": self.ai_bg_path or "",
            "lut_preset": self.combo_lut.currentIndex(),
            "lut_path": self.lut_path or "",
            "lut_intensity": self.slider_lut_intensity.value(),
            "scene_mode": self.engine.scene_mode,
            "start_minimized": self.chk_start_minimized.isChecked(),
        }
        config.save_config(c)

    def closeEvent(self, event):
        self._save_settings()
        self.engine.stop_virtual_camera()
        self.engine.stop_recording()
        self.engine.stop_local_cam2()
        self.engine.stop_capture()
        self.audio.stop()
        if self.server:
            self.server.stop()
        if hasattr(self, 'tray') and self.tray:
            self.tray.hide()
        event.accept()

if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = MainWindow()
    if not window.cfg.get("start_minimized", False):
        window.show()
    sys.exit(app.exec())
