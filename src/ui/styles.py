BG_DARK = '#070707'
CARD_BG = '#0b0b0b'
SIDEBAR_BG = '#090909'

BORDER = 'rgba(208, 206, 202, 0.16)'
BORDER_DIM = 'rgba(208, 206, 202, 0.09)'
BORDER_STRONG = 'rgba(208, 206, 202, 0.34)'
HAIRLINE = 'rgba(255, 255, 255, 0.07)'

ACCENT = '#cecbc6'
ACCENT_GLOW = 'rgba(208, 206, 202, 0.28)'
ACCENT_DIM = 'rgba(208, 206, 202, 0.028)'

TEXT_PRIMARY = '#dcdad6'
TEXT_SECONDARY = '#979490'
TEXT_TERTIARY = '#78756f'
TEXT_LABEL = '#86837e'
TEXT_BRIGHT = '#f0efec'

SUCCESS = '#6f8f6a'
ERROR = '#93273c'
ERROR_BG = 'rgba(147, 39, 60, 0.14)'
ERROR_BORDER = 'rgba(147, 39, 60, 0.42)'
WARN = '#b0ada8'
INFO = '#c6c3be'

FONT_UI = 'Noto Sans'
FONT_HEADER = 'Cinzel'
FONT_BODY = 'EB Garamond'
FONT_MONO = 'IBM Plex Mono'
FONT_LOG = FONT_MONO
FONT_ICON = 'Material Symbols Outlined'

GLOW = f'0 0 24px {ACCENT_GLOW}'

SECTION_TITLE = (
    f"font-family: '{FONT_HEADER}'; font-size: 12.5px; font-weight: 600; "
    f"letter-spacing: 0.26em; text-transform: uppercase; color: #d6d4d0;"
)


def apply_theme(app):
    app.setStyleSheet(f'''
        QMainWindow {{
            background-color: {BG_DARK};
        }}
        QWidget {{
            background-color: transparent;
            color: {TEXT_PRIMARY};
            font-family: '{FONT_BODY}', Georgia, serif;
        }}
        QLabel {{
            background: transparent;
        }}
        QToolTip {{
            background: #111111;
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER};
            padding: 6px 10px;
            font-family: '{FONT_BODY}', Georgia, serif;
            font-size: 12px;
        }}
        QTableWidget {{
            background: {CARD_BG};
            alternate-background-color: rgba(255, 255, 255, 0.025);
            border: 1px solid {BORDER};
            border-radius: 2px;
            gridline-color: transparent;
            color: {TEXT_PRIMARY};
        }}
        QTableWidget::item {{
            padding: 7px 8px;
            border: none;
        }}
        QTableWidget::item:selected {{
            background: {ACCENT_DIM};
            color: {ACCENT};
        }}
        QHeaderView::section {{
            background: #17151e;
            color: {TEXT_LABEL};
            padding: 10px 8px;
            border: none;
            border-bottom: 1px solid {HAIRLINE};
            font-family: '{FONT_HEADER}', serif;
            font-weight: 600;
            font-size: 10px;
            text-transform: uppercase;
            letter-spacing: 0.2em;
        }}
        QScrollBar:vertical {{
            width: 8px;
            background: transparent;
        }}
        QScrollBar::handle:vertical {{
            background: {BORDER};
            border-radius: 2px;
            min-height: 30px;
        }}
        QScrollBar::handle:vertical:hover {{
            background: {BORDER_STRONG};
        }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
            height: 0;
        }}
        QScrollBar:horizontal {{
            height: 8px;
            background: transparent;
        }}
        QScrollBar::handle:horizontal {{
            background: {BORDER};
            border-radius: 2px;
            min-width: 30px;
        }}
        QScrollBar::handle:horizontal:hover {{
            background: {BORDER_STRONG};
        }}
        QPlainTextEdit {{
            background: {CARD_BG};
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER};
            border-radius: 2px;
            padding: 12px;
            font-family: '{FONT_LOG}', monospace;
            font-size: 12px;
        }}
        QLineEdit {{
            background: {ACCENT_DIM};
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER};
            border-radius: 2px;
            padding: 8px 12px;
            font-family: '{FONT_BODY}', Georgia, serif;
            font-size: 13px;
        }}
        QLineEdit:focus {{
            border-color: {ACCENT};
        }}
        QPushButton {{
            background: transparent;
            color: {TEXT_PRIMARY};
            border: 1px solid {BORDER};
            border-radius: 2px;
            padding: 8px 18px;
            font-family: '{FONT_HEADER}', serif;
            font-size: 12px;
            font-weight: 700;
            letter-spacing: 0.16em;
        }}
        QPushButton:hover {{
            border-color: {ACCENT};
            color: {ACCENT};
        }}
        QPushButton:pressed {{
            background: {ACCENT_DIM};
        }}
        QPushButton:disabled {{
            border-color: {BORDER_DIM};
            color: {TEXT_TERTIARY};
        }}
    ''')


def panel_style() -> str:
    return f'''
        background: {CARD_BG};
        border: 1px solid {BORDER};
        border-radius: 2px;
    '''


def glass_card() -> str:
    return f'''
        background: {CARD_BG};
        border: 1px solid {BORDER};
        border-radius: 2px;
        padding: 20px 22px;
    '''


def solid_button(filled: bool = False) -> str:
    background = '#040404' if filled else 'transparent'
    return f'''
        QPushButton {{
            background: {background};
            color: {TEXT_BRIGHT if filled else ACCENT};
            border: 1px double {BORDER_STRONG};
            border-radius: 2px;
            padding: 13px 0;
            font-family: '{FONT_HEADER}', serif;
            font-size: 12.5px;
            font-weight: 700;
            letter-spacing: 0.22em;
        }}
        QPushButton:hover {{
            background: #000000;
        }}
        QPushButton:disabled {{
            border-color: {BORDER_DIM};
            color: {TEXT_TERTIARY};
        }}
    '''


def icon_label_style(size: int = 20, color: str = ACCENT) -> str:
    return f"font-family: '{FONT_ICON}'; font-size: {size}px; color: {color}; background: transparent;"
