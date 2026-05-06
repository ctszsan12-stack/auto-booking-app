from __future__ import annotations

import os


PROFILES = {
    "a": {
        "name": "Version A",
        "font": "10pt",
        "page_padding": "12px",
        "section_padding": "10px",
        "row_height": 30,
        "radius": 6,
        "nav_width": 164,
        "status_height": 96,
    },
    "b": {
        "name": "Version B",
        "font": "10.5pt",
        "page_padding": "16px",
        "section_padding": "12px",
        "row_height": 34,
        "radius": 7,
        "nav_width": 180,
        "status_height": 108,
    },
    "c": {
        "name": "Version C",
        "font": "11pt",
        "page_padding": "22px",
        "section_padding": "16px",
        "row_height": 38,
        "radius": 8,
        "nav_width": 200,
        "status_height": 122,
    },
}


def current_profile_key() -> str:
    value = os.environ.get("CUIBANG_THEME_PROFILE", "b").strip().lower()
    return value if value in PROFILES else "b"


def current_profile() -> dict[str, object]:
    return PROFILES[current_profile_key()]


def build_stylesheet() -> str:
    profile = current_profile()
    radius = profile["radius"]
    return f"""
    * {{
        font-family: "Noto Sans TC", "Microsoft JhengHei UI", "Microsoft JhengHei", "Microsoft YaHei UI", "Segoe UI Variable", "Segoe UI";
        font-size: {profile["font"]};
        letter-spacing: 0px;
    }}
    QMainWindow, QWidget#appRoot {{
        background: #F8FAFC;
        color: #111827;
    }}
    QWidget#pageRoot {{
        background: #F8FAFC;
    }}
    QFrame#sidebar {{
        background: #FFFFFF;
        border-right: 1px solid #E5E7EB;
    }}
    QLabel#appTitle {{
        color: #111827;
        font-size: 12pt;
        font-weight: 700;
    }}
    QLabel#appVersion, QLabel#mutedText, QLabel[muted="true"] {{
        color: #6B7280;
    }}
    QPushButton#navButton {{
        border: 1px solid transparent;
        border-radius: 6px;
        color: #374151;
        text-align: left;
        padding: 9px 10px;
        background: transparent;
        font-weight: 600;
    }}
    QPushButton#navButton:hover {{
        background: #F3F6FB;
        border-color: #E5E7EB;
    }}
    QPushButton#navButton:checked {{
        color: #2563EB;
        background: #EFF6FF;
        border-color: #BFDBFE;
    }}
    QLabel#pageTitle {{
        color: #111827;
        font-size: 18pt;
        font-weight: 750;
    }}
    QLabel#pageSubtitle {{
        color: #6B7280;
        font-size: 10pt;
    }}
    QGroupBox {{
        background: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-radius: {radius}px;
        margin-top: 18px;
        padding: {profile["section_padding"]};
        font-weight: 700;
    }}
    QGroupBox::title {{
        subcontrol-origin: margin;
        left: 12px;
        top: 0px;
        padding: 0 6px;
        color: #111827;
        background: #F8FAFC;
    }}
    QFrame[surface="true"], QFrame#statusBanner {{
        background: #FFFFFF;
        border: 1px solid #E5E7EB;
        border-radius: {radius}px;
    }}
    QFrame#statusBanner {{
        min-height: {profile["status_height"]}px;
    }}
    QLabel#statusMain {{
        color: #16A34A;
        font-size: 26pt;
        font-weight: 800;
    }}
    QLabel#statusMeta {{
        color: #374151;
        font-weight: 650;
    }}
    QLabel#badgeSuccess {{
        color: #166534;
        background: #DCFCE7;
        border: 1px solid #BBF7D0;
        border-radius: 10px;
        padding: 2px 8px;
        font-weight: 700;
    }}
    QLabel#badgeWarning {{
        color: #92400E;
        background: #FEF3C7;
        border: 1px solid #FDE68A;
        border-radius: 10px;
        padding: 2px 8px;
        font-weight: 700;
    }}
    QLabel#badgeError {{
        color: #991B1B;
        background: #FEE2E2;
        border: 1px solid #FECACA;
        border-radius: 10px;
        padding: 2px 8px;
        font-weight: 700;
    }}
    QPushButton {{
        background: #FFFFFF;
        color: #111827;
        border: 1px solid #D1D5DB;
        border-radius: 6px;
        padding: 7px 12px;
        font-weight: 650;
    }}
    QPushButton:hover {{
        background: #F9FAFB;
        border-color: #9CA3AF;
    }}
    QPushButton:focus {{
        border: 2px solid #2563EB;
        padding: 6px 11px;
    }}
    QPushButton:disabled {{
        color: #9CA3AF;
        background: #F3F4F6;
        border-color: #E5E7EB;
    }}
    QPushButton[variant="primary"] {{
        background: #2563EB;
        color: #FFFFFF;
        border-color: #2563EB;
    }}
    QPushButton[variant="primary"]:hover {{
        background: #1D4ED8;
        border-color: #1D4ED8;
    }}
    QPushButton[variant="danger"] {{
        color: #DC2626;
        border-color: #FCA5A5;
        background: #FFFFFF;
    }}
    QPushButton[variant="danger"]:hover {{
        background: #FEF2F2;
    }}
    QPushButton[variant="ghost"] {{
        background: transparent;
        border-color: transparent;
        color: #2563EB;
    }}
    QLineEdit, QComboBox, QDateEdit, QTimeEdit, QSpinBox {{
        color: #111827;
        background: #FFFFFF;
        border: 1px solid #D1D5DB;
        border-radius: 5px;
        padding: 6px 8px;
        min-height: 24px;
    }}
    QLineEdit:focus, QComboBox:focus, QDateEdit:focus, QTimeEdit:focus, QSpinBox:focus {{
        border: 2px solid #2563EB;
        padding: 5px 7px;
    }}
    QComboBox::drop-down {{
        border: none;
        width: 24px;
    }}
    QCheckBox {{
        spacing: 8px;
    }}
    QTableWidget {{
        background: #FFFFFF;
        alternate-background-color: #F9FAFB;
        color: #111827;
        border: 1px solid #E5E7EB;
        border-radius: {radius}px;
        gridline-color: #E5E7EB;
        selection-background-color: #DBEAFE;
        selection-color: #111827;
        outline: 0;
    }}
    QTableWidget::item {{
        padding: 4px 6px;
    }}
    QTableWidget::item:selected {{
        background: #DBEAFE;
        color: #111827;
    }}
    QHeaderView::section {{
        background: #F3F4F6;
        color: #374151;
        border: 0;
        border-right: 1px solid #E5E7EB;
        border-bottom: 1px solid #E5E7EB;
        padding: 7px 8px;
        font-weight: 750;
    }}
    QScrollBar:vertical {{
        background: #F3F4F6;
        width: 12px;
        margin: 0;
    }}
    QScrollBar::handle:vertical {{
        background: #CBD5E1;
        border-radius: 6px;
        min-height: 36px;
    }}
    QScrollBar::handle:vertical:hover {{
        background: #94A3B8;
    }}
    QTextEdit#logConsole {{
        background: #111827;
        color: #D1D5DB;
        border: 1px solid #374151;
        border-radius: {radius}px;
        font-family: "Cascadia Mono", "Consolas", monospace;
        font-size: 10pt;
        padding: 10px;
    }}
    QSplitter::handle {{
        background: #E5E7EB;
    }}
    """
