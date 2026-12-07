#!/usr/bin/env python3
"""Entrypoint: python -m bmw.app  (of python main.py)."""
import sys

from PyQt6.QtCore import QCoreApplication, Qt
from PyQt6.QtWidgets import QApplication

from bmw.config import load_config
from bmw.ui.main_window import E46Dashboard


def main(argv=None):
    cfg = load_config(argv)
    # QtWebEngine (kaart) vraagt dit vóór het aanmaken van de QApplication
    QCoreApplication.setAttribute(Qt.ApplicationAttribute.AA_ShareOpenGLContexts)
    app = QApplication(sys.argv[:1])
    dash = E46Dashboard(cfg)  # noqa: F841 (referentie vasthouden)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
