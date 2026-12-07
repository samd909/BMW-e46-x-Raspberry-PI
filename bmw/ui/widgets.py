"""Herbruikbare UI-onderdelen."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QHBoxLayout, QFrame, QProgressBar, QSizePolicy
)


def hline():
    f = QFrame()
    f.setObjectName("hline")
    return f


def vline():
    f = QFrame()
    f.setObjectName("vline")
    return f


def heading(text):
    lbl = QLabel(text)
    lbl.setObjectName("heading")
    return lbl


class Metric(QWidget):
    """One clean reading: small label, big number, unit. Optional thin bar."""

    def __init__(self, title, unit, large=False, maximum=None, decimals=0, parent=None):
        super().__init__(parent)
        self.maximum = maximum
        self.decimals = decimals
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self.title = QLabel(title)
        self.title.setObjectName("metricTitle")

        self.value = QLabel("--")
        self.value.setObjectName("metricValueLg" if large else "metricValueSm")

        self.unit = QLabel(unit)
        self.unit.setObjectName("metricUnit")

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.value, alignment=Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self.unit, alignment=Qt.AlignmentFlag.AlignBottom)
        row.addStretch()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 12, 24, 12)
        layout.setSpacing(6)
        layout.addWidget(self.title)
        layout.addStretch(1)
        layout.addLayout(row)

        self.bar = None
        if maximum:
            self.bar = QProgressBar()
            self.bar.setRange(0, maximum)
            self.bar.setValue(0)
            self.bar.setTextVisible(False)
            layout.addWidget(self.bar)

    def configure(self, title, unit, maximum=None, decimals=0):
        """Dezelfde tegel voor een andere waarde gebruiken (bv. als de DME de oorspronkelijke niet kent)."""
        self.title.setText(title)
        self.unit.setText(unit)
        self.decimals = decimals
        if self.bar and maximum:
            self.maximum = maximum
            self.bar.setRange(0, maximum)

    def set_unavailable(self):
        """De bron levert deze waarde niet (anders dan '--' = even geen meting)."""
        self.value.setText("N/A")
        if self.bar:
            self.bar.setValue(0)

    def set_value(self, value):
        if value is None:
            self.value.setText("--")
            if self.bar:
                self.bar.setValue(0)
            return
        if self.maximum:
            value = max(0, min(self.maximum, value))
            self.bar.setValue(int(value))
        self.value.setText(f"{value:,.{self.decimals}f}")
