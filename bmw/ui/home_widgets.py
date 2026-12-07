"""Zelfgetekende HOME-onderdelen: toerenteller met snelheid, E46 van boven, volume-OSD."""
import math

from PyQt6.QtCore import Qt, QPointF, QRectF, QTimer
from PyQt6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QWidget

from bmw.ui.theme import ACCENT, ACCENT_DIM, ACCENT_HI, LINE

RED = "#FF2A2A"


def _font(px, weight=QFont.Weight.Light, spacing=0.0):
    f = QFont("DejaVu Sans")
    f.setPixelSize(px)
    f.setWeight(weight)
    if spacing:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, spacing)
    return f


class RpmGauge(QWidget):
    """Boog van 240° voor het toerental (0-7000, rode zone vanaf 6500) met de snelheid in het midden."""
    MAX_RPM, REDLINE = 7000, 6500
    START, SWEEP = 210.0, -240.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rpm = None
        self.speed = None
        self._shown = 0.0
        self._timer = QTimer(self)             # naald loopt zacht naar de nieuwe waarde
        self._timer.timeout.connect(self._step)
        self._timer.start(33)

    def set_values(self, rpm, speed):
        self.rpm, self.speed = rpm, speed

    def _step(self):
        target = max(0.0, min(self.MAX_RPM, self.rpm or 0.0))
        if abs(target - self._shown) > 1:
            self._shown += (target - self._shown) * 0.25
            self.update()

    def _pt(self, cx, cy, r, rpm):
        a = math.radians(self.START + self.SWEEP * rpm / self.MAX_RPM)
        return QPointF(cx + r * math.cos(a), cy - r * math.sin(a))

    def _arc(self, rect, a0, a1):
        path = QPainterPath()
        s0 = self.START + self.SWEEP * a0 / self.MAX_RPM
        path.arcMoveTo(rect, s0)
        path.arcTo(rect, s0, self.SWEEP * (a1 - a0) / self.MAX_RPM)
        return path

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        r = min(w, h * 1.08) * 0.43
        cx, cy = w / 2, h * 0.53
        rect = QRectF(cx - r, cy - r, 2 * r, 2 * r)
        width = max(10, r * 0.085)

        def pen(color, wd):
            q = QPen(QColor(color), wd)
            q.setCapStyle(Qt.PenCapStyle.RoundCap)
            return q

        p.setPen(pen(LINE, width))
        p.drawPath(self._arc(rect, 0, self.MAX_RPM))
        p.setPen(pen("#4A1410", width))
        p.drawPath(self._arc(rect, self.REDLINE, self.MAX_RPM))
        if self._shown > 5:
            glow = QColor(ACCENT)
            glow.setAlpha(60)
            p.setPen(pen(glow, width * 1.9))
            p.drawPath(self._arc(rect, 0, min(self._shown, self.MAX_RPM)))
            p.setPen(pen(RED if self._shown >= self.REDLINE else ACCENT, width))
            p.drawPath(self._arc(rect, 0, min(self._shown, self.MAX_RPM)))

        # streepjes en cijfers (x1000)
        for v in range(0, self.MAX_RPM + 1, 500):
            major = v % 1000 == 0
            p.setPen(QPen(QColor(RED if v >= self.REDLINE else ACCENT_DIM), 2 if major else 1))
            p.drawLine(self._pt(cx, cy, r - width * (1.0 if major else 0.9), v),
                       self._pt(cx, cy, r - width * (1.7 if major else 1.3), v))
            if major:
                p.setFont(_font(max(11, int(r * 0.075)), QFont.Weight.DemiBold))
                p.setPen(QColor(RED if v >= self.REDLINE else ACCENT_DIM))
                c = self._pt(cx, cy, r - width * 2.8, v)
                p.drawText(QRectF(c.x() - 16, c.y() - 10, 32, 20), Qt.AlignmentFlag.AlignCenter, str(v // 1000))

        # midden: snelheid groot, toerental klein
        p.setPen(QColor(ACCENT))
        p.setFont(_font(int(r * 0.62)))
        speed = "--" if self.speed is None else f"{self.speed:.0f}"
        p.drawText(QRectF(cx - r, cy - r * 0.50, 2 * r, r * 0.80), Qt.AlignmentFlag.AlignCenter, speed)
        p.setPen(QColor(ACCENT_DIM))
        p.setFont(_font(max(11, int(r * 0.09)), QFont.Weight.Bold, 3))
        p.drawText(QRectF(cx - r, cy + r * 0.28, 2 * r, r * 0.16), Qt.AlignmentFlag.AlignCenter, "KM/H")
        p.setPen(QColor(ACCENT_HI))
        p.setFont(_font(max(14, int(r * 0.13)), QFont.Weight.Normal))
        rpm = "--" if self.rpm is None else f"{self.rpm:,.0f}".replace(",", ".")
        p.drawText(QRectF(cx - r, cy + r * 0.50, 2 * r, r * 0.22), Qt.AlignmentFlag.AlignCenter, f"{rpm}  RPM")


class CarView(QWidget):
    """E46 van boven. Open deuren zwaaien uit, motorkap en kofferbak lichten op."""
    # tekenvlak 100 x 230, voorkant boven

    def __init__(self, parent=None):
        super().__init__(parent)
        self.state = None
        self.setMinimumWidth(180)

    def set_state(self, state):
        self.state = state
        self.update()

    def _open(self, part):
        return bool(self.state and getattr(self.state, part))

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        label_h = 34
        s = min(self.width() / 124, (self.height() - label_h) / 240)
        p.translate((self.width() - 100 * s) / 2, 8)
        p.scale(s, s)

        body_fill, edge = QColor("#0C0605"), QColor("#5C2A18")
        glass = QColor("#1A0D08")

        def shape(path, fill, outline=edge, width=1.2):
            p.setPen(QPen(outline, width))
            p.setBrush(fill)
            p.drawPath(path)

        def rrect(x, y, w, h, rad):
            path = QPainterPath()
            path.addRoundedRect(QRectF(x, y, w, h), rad, rad)
            return path

        def poly(points):
            path = QPainterPath()
            path.addPolygon(QPolygonF([QPointF(*pt) for pt in points]))
            path.closeSubpath()
            return path

        def lit(path, extra=None):
            glow = QColor(ACCENT)
            glow.setAlpha(70)
            p.setPen(QPen(glow, 6))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPath(path)
            fill = QColor(ACCENT)
            fill.setAlpha(210)
            shape(path, fill, QColor(ACCENT_HI), 1.5)

        # wielen
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1E100B"))
        for x in (6, 87):
            for y in (36, 164):
                p.drawRoundedRect(QRectF(x, y, 7, 24), 2.5, 2.5)

        # carrosserie
        body = QPainterPath()
        body.moveTo(32, 6)
        body.cubicTo(42, 3, 58, 3, 68, 6)
        body.cubicTo(80, 10, 86, 22, 86, 40)
        body.lineTo(86, 190)
        body.cubicTo(86, 208, 80, 220, 66, 223)
        body.cubicTo(58, 225, 42, 225, 34, 223)
        body.cubicTo(20, 220, 14, 208, 14, 190)
        body.lineTo(14, 40)
        body.cubicTo(14, 22, 20, 10, 32, 6)
        shape(body, body_fill, QColor("#7A3A22"), 1.6)

        # ruiten en dak
        shape(poly([(25, 76), (75, 76), (69, 100), (31, 100)]), glass)
        shape(rrect(31, 100, 38, 52, 6), QColor("#100806"))
        shape(poly([(31, 152), (69, 152), (75, 174), (25, 174)]), glass)

        # koplampen / achterlichten
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#3A1D12"))
        for x in (18, 70):
            p.drawRoundedRect(QRectF(x, 10, 12, 5), 2, 2)
        p.setBrush(QColor("#5A1810"))
        for x in (18, 71):
            p.drawRoundedRect(QRectF(x, 217, 11, 4), 2, 2)

        # motorkap en kofferbak (lichten op, en komen iets los van de auto)
        hood = rrect(23, 16, 54, 56, 10)
        trunk = rrect(24, 178, 52, 36, 8)
        if self._open("hood"):
            p.save()
            p.translate(0, -7)
            lit(hood)
            p.restore()
        else:
            shape(hood, QColor("#0F0807"))
        if self._open("trunk"):
            p.save()
            p.translate(0, 7)
            lit(trunk)
            p.restore()
        else:
            shape(trunk, QColor("#0F0807"))

        # deuren: scharnier aan de voorkant, open = naar buiten zwaaien
        for part, left, y0, y1 in (("fl", True, 86, 128), ("rl", True, 130, 170),
                                   ("fr", False, 86, 128), ("rr", False, 130, 170)):
            x0 = 14 if left else 72
            door = rrect(x0, y0, 14, y1 - y0, 3)
            if self._open(part):
                p.save()
                hinge = QPointF(x0 + (0 if left else 14), y0)
                p.translate(hinge)
                p.rotate(30 if left else -30)
                p.translate(-hinge)
                lit(door)
                p.restore()
            else:
                shape(door, QColor("#0F0807"))

        # spiegels
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#5C2A18"))
        p.drawEllipse(QRectF(6, 80, 9, 6))
        p.drawEllipse(QRectF(85, 80, 9, 6))

        # statusregel
        p.resetTransform()
        names = self.state.open_names() if self.state else []
        p.setFont(_font(11, QFont.Weight.Bold, 2))
        p.setPen(QColor(ACCENT if names else ACCENT_DIM))
        text = ("OPEN: " + ", ".join(n.upper() for n in names)) if names else "ALLES DICHT"
        p.drawText(QRectF(0, self.height() - label_h, self.width(), label_h),
                   Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, text)


class VolumeOSD(QWidget):
    """Korte volumebalk onderin beeld bij gebruik van de stuurknoppen."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setFixedSize(380, 64)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.value = 0
        self._hide = QTimer(self)
        self._hide.setSingleShot(True)
        self._hide.timeout.connect(self.hide)
        self.hide()

    def show_volume(self, value):
        self.value = max(0, min(100, int(value)))
        self.reposition()
        self.show()
        self.raise_()
        self.update()
        self._hide.start(1600)

    def reposition(self):
        par = self.parentWidget()
        if par:
            self.move((par.width() - self.width()) // 2, 84)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(ACCENT), 1.5))
        p.setBrush(QColor(0, 0, 0, 235))
        p.drawRoundedRect(QRectF(1, 1, self.width() - 2, self.height() - 2), 14, 14)
        p.setPen(QColor(ACCENT_DIM))
        p.setFont(_font(12, QFont.Weight.Bold, 3))
        p.drawText(QRectF(20, 0, 60, self.height()), Qt.AlignmentFlag.AlignVCenter, "VOL")
        bar = QRectF(84, self.height() / 2 - 3, 220, 6)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1A1A1A"))
        p.drawRoundedRect(bar, 3, 3)
        p.setBrush(QColor(ACCENT))
        p.drawRoundedRect(QRectF(bar.x(), bar.y(), bar.width() * self.value / 100, 6), 3, 3)
        p.setPen(QColor(ACCENT))
        p.setFont(_font(24))
        p.drawText(QRectF(300, 0, 70, self.height()), Qt.AlignmentFlag.AlignCenter, str(self.value))
