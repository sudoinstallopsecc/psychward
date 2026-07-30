import os
import sys

from src.controller import PsychWardController


CONFIG_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'config')
FONTS_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), 'assets', 'fonts')

FONT_FILES = [
    'Cinzel.ttf',
    'MaterialSymbolsOutlined.ttf',
    'EBGaramond-Regular.ttf',
    'EBGaramond-Italic.ttf',
    'EBGaramond-Medium.ttf',
    'EBGaramond-SemiBold.ttf',
    'IBMPlexMono-Regular.ttf',
    'IBMPlexMono-Medium.ttf',
]


def _load_fonts() -> None:
    from PySide6.QtGui import QFontDatabase

    for name in FONT_FILES:
        path = os.path.join(FONTS_DIR, name)
        if os.path.isfile(path):
            QFontDatabase.addApplicationFont(path)


def main() -> None:
    from PySide6.QtWidgets import QApplication
    from src.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName('Psych Ward')
    app.setDesktopFileName('psych-ward')
    _load_fonts()
    from src.ui.icon import app_icon
    app.setWindowIcon(app_icon())
    controller = PsychWardController(CONFIG_DIR)
    window = MainWindow(controller)
    window.show()
    # The privileged helper is a child process; make sure it goes away with us.
    app.aboutToQuit.connect(controller.services.shutdown)
    sys.exit(app.exec())


if __name__ == '__main__':
    main()
