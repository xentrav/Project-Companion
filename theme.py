"""Dark theme (QSS) and the colour palette used by the main window."""
BG = "#0f1115"
SIDEBAR = "#14171d"
CARD = "#1a1e26"
BORDER = "#232933"
TEXT = "#e5e7eb"
MUTED = "#9ca3af"
ACCENT = "#4f46e5"
ACCENT2 = "#06b6d4"

QSS = f"""
QWidget {{ background: {BG}; color: {TEXT}; font-family: 'Segoe UI'; font-size: 10pt; }}
QLabel {{ background: transparent; }}
#Sidebar {{ background: {SIDEBAR}; border-right: 1px solid #1f242c; }}
#Brand {{ font-size: 12pt; font-weight: 600; color: #ffffff; }}
#NavButton {{ text-align: left; padding: 11px 14px; border: none; border-radius: 8px;
              color: {MUTED}; background: transparent; font-size: 10.5pt; }}
#NavButton:hover {{ background: #1c2129; color: {TEXT}; }}
#NavButton:checked {{ background: #232a38; color: #ffffff; }}
#Version {{ color: #5b6472; font-size: 8.5pt; }}
#PageTitle {{ font-size: 18pt; font-weight: 600; color: #ffffff; }}
#PageSub {{ color: {MUTED}; }}
#Card {{ background: {CARD}; border: 1px solid {BORDER}; border-radius: 12px; }}
#CardTitle {{ font-size: 11pt; font-weight: 600; color: #f3f4f6; }}
#Muted {{ color: {MUTED}; }}
#Big {{ font-size: 15pt; font-weight: 600; color: #ffffff; }}
#Live {{ font-size: 11pt; color: #f3f4f6; }}
#Chip {{ background: #12151b; border: 1px solid #2a313c; border-radius: 10px; padding: 3px 10px; color: {MUTED}; }}
#ChipGood {{ background: #0f2a22; border: 1px solid #14532d; border-radius: 10px; padding: 3px 10px; color: #4ade80; }}
#ChipBad {{ background: #2d1518; border: 1px solid #7f1d1d; border-radius: 10px; padding: 3px 10px; color: #f87171; }}
#ChipWarn {{ background: #2a2210; border: 1px solid #854d0e; border-radius: 10px; padding: 3px 10px; color: #fbbf24; }}
QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
    background: #12151b; border: 1px solid #2a313c; border-radius: 8px; padding: 6px 9px; min-height: 20px; }}
QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{ border: 1px solid {ACCENT2}; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox QAbstractItemView {{ background: {CARD}; border: 1px solid #2a313c; selection-background-color: #2b3445; }}
QPushButton {{ background: #232a38; border: 1px solid #2f3846; border-radius: 8px; padding: 7px 16px; }}
QPushButton:hover {{ background: #2b3445; }}
QPushButton:disabled {{ color: #6b7280; background: #1a1f28; }}
QPushButton#Primary {{ border: none; color: #ffffff; font-weight: 600;
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {ACCENT}, stop:1 {ACCENT2}); }}
QPushButton#Primary:disabled {{ background: #262c37; color: #6b7280; }}
QPushButton#Seg {{ border-radius: 8px; padding: 8px 22px; background: #12151b; color: {MUTED}; }}
QPushButton#Seg:checked {{ background: #263043; color: #ffffff; border: 1px solid {ACCENT2}; }}
QSlider::groove:horizontal {{ height: 6px; background: #2a313c; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {ACCENT2}; border-radius: 3px; }}
QSlider::handle:horizontal {{ background: #ffffff; width: 16px; margin: -6px 0; border-radius: 8px; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ padding: 8px 6px; border-bottom: 1px solid #222832; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: #2f3846; border-radius: 5px; min-height: 30px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
#Footer {{ background: {SIDEBAR}; border-top: 1px solid #1f242c; }}
QToolTip {{ background: {CARD}; color: {TEXT}; border: 1px solid #2a313c; }}
"""
