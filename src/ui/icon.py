import os

from PySide6.QtGui import QIcon


ICON_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.dirname(__file__))), 'assets', 'icons'
)
ICON_SIZES = (16, 22, 24, 32, 48, 64, 128, 256, 512)

_cached: QIcon | None = None


def app_icon() -> QIcon:
    """The application icon, with every size the theme may ask for.

    Falls back to the installed theme icon when the bundled files are missing,
    so a stripped-down install still shows something sensible.
    """
    global _cached
    if _cached is not None:
        return _cached
    icon = QIcon()
    for size in ICON_SIZES:
        path = os.path.join(ICON_DIR, f'psych-ward-{size}.png')
        if os.path.isfile(path):
            icon.addFile(path)
    if icon.isNull():
        icon = QIcon.fromTheme('psych-ward')
    _cached = icon
    return icon
