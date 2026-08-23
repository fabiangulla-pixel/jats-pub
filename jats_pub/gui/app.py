"""Punto de entrada de la GUI: `jats-pub gui` (ver cli.py) o
`python -m jats_pub.gui.app`.
"""

import sys


def main() -> int:
    from PySide6.QtWidgets import QApplication

    from jats_pub.gui.main_window import MainWindow

    app = QApplication.instance() or QApplication(sys.argv)
    ventana = MainWindow()
    ventana.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
