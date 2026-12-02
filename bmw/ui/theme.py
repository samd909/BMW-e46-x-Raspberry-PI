"""Kleuren en Qt-stylesheet: het hele thema staat op één plek."""

# E46 instrument-cluster lighting: red-orange on pure black
ACCENT = "#FF4A1C"      # main red-orange
ACCENT_HI = "#FF6A3D"   # hover / highlights
ACCENT_DIM = "#8A2A12"  # labels, secondary text
LINE = "#2B1610"        # hairlines and outlines
BG = "#000000"

STYLE = f"""
QMainWindow, QWidget {{
    background-color: {BG};
    color: {ACCENT};
    font-family: 'Segoe UI', 'DejaVu Sans', Arial, sans-serif;
}}
QLabel {{ background: transparent; }}

/* ---- buttons: outline only ---- */
QPushButton {{
    background-color: transparent;
    color: {ACCENT};
    border: 1px solid {LINE};
    border-radius: 10px;
    padding: 6px 14px;
    min-height: 40px;
    font-size: 13px;
    font-weight: 700;
    letter-spacing: 1px;
}}
QPushButton:hover {{ border-color: {ACCENT}; color: {ACCENT_HI}; }}
QPushButton:pressed {{ background-color: {ACCENT}; color: {BG}; border-color: {ACCENT}; }}
QPushButton[class="primary"] {{
    background-color: {ACCENT};
    color: {BG};
    border: none;
}}
QPushButton[class="primary"]:hover {{ background-color: {ACCENT_HI}; color: {BG}; }}

/* ---- top navigation ---- */
QPushButton#navBtn {{
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0px;
    color: {ACCENT_DIM};
    font-size: 13px;
    letter-spacing: 2px;
}}
QPushButton#navBtn:hover {{ color: {ACCENT_HI}; }}
QPushButton#navBtn:checked {{ color: {ACCENT}; border-bottom: 2px solid {ACCENT}; }}

/* ---- demo-knop in de topbalk ---- */
QPushButton#demoBtn {{
    min-height: 0px;
    padding: 0px;
    border: 1px solid {ACCENT_DIM};
    border-radius: 8px;
    color: {ACCENT_DIM};
    font-size: 11px;
    letter-spacing: 2px;
}}
QPushButton#demoBtn:hover {{ border-color: {ACCENT}; color: {ACCENT_HI}; }}
QPushButton#demoBtn:checked {{ background-color: {ACCENT}; border-color: {ACCENT}; color: {BG}; }}

/* ---- play button ---- */
QPushButton#playBtn {{
    background-color: {ACCENT};
    color: {BG};
    border: none;
    border-radius: 44px;
    font-size: 32px;
    padding: 0px;
}}
QPushButton#playBtn:pressed {{ background-color: {ACCENT_HI}; }}

/* ---- dividers ---- */
QFrame#hline {{ background-color: {LINE}; border: none; max-height: 1px; min-height: 1px; }}
QFrame#vline {{ background-color: {LINE}; border: none; max-width: 1px; min-width: 1px; }}

/* ---- metrics ---- */
QLabel#metricTitle {{
    color: {ACCENT_DIM};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 3px;
}}
QLabel#metricValueLg {{ color: {ACCENT}; font-size: 76px; font-weight: 300; }}
QLabel#metricValueSm {{ color: {ACCENT}; font-size: 38px; font-weight: 300; }}
QLabel#metricUnit {{
    color: {ACCENT_DIM};
    font-size: 13px;
    font-weight: 700;
    padding-bottom: 10px;
}}
QProgressBar {{
    background-color: #151515;
    border: none;
    border-radius: 2px;
    min-height: 4px;
    max-height: 4px;
}}
QProgressBar::chunk {{ background-color: {ACCENT}; border-radius: 2px; }}

/* ---- text ---- */
QLabel#heading {{
    color: {ACCENT_DIM};
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 3px;
}}
QLabel#bigTitle {{ color: {ACCENT}; font-size: 22px; font-weight: 300; letter-spacing: 3px; }}
QLabel#muted {{ color: {ACCENT_DIM}; font-size: 12px; letter-spacing: 1px; }}

/* ---- inputs ---- */
QLineEdit {{
    background-color: {BG};
    color: {ACCENT_HI};
    border: 1px solid {LINE};
    border-radius: 8px;
    padding: 8px;
    font-size: 13px;
    selection-background-color: {ACCENT};
    selection-color: {BG};
}}
QLineEdit:focus {{ border-color: {ACCENT}; }}
QTextEdit {{
    background-color: {BG};
    color: {ACCENT_DIM};
    border: 1px solid {LINE};
    border-radius: 8px;
    font-family: Consolas, monospace;
    font-size: 11px;
}}
QSlider::groove:horizontal {{ height: 4px; background: #1A1A1A; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT}; border-radius: 2px; }}
QSlider::handle:horizontal {{
    background: {ACCENT_HI};
    width: 26px;
    margin: -11px 0;
    border-radius: 13px;
}}
QCheckBox {{
    color: {ACCENT};
    spacing: 12px;
    font-weight: 700;
    font-size: 12px;
    letter-spacing: 1px;
}}
QCheckBox::indicator {{
    width: 22px;
    height: 22px;
    border: 1px solid {ACCENT_DIM};
    border-radius: 6px;
    background: {BG};
}}
QCheckBox::indicator:checked {{ background: {ACCENT}; border-color: {ACCENT}; }}
"""
