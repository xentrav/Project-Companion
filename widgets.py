"""Custom controls for the main window: power button, switch, mic meter, cards."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLabel, QSlider, QVBoxLayout, QWidget,
)


class Switch(QAbstractButton):
    """On/off toggle (pill shape)."""

    def __init__(self, checked=False):
        super().__init__()
        self.setCheckable(True)
        self.setChecked(checked)
        self.setFixedSize(46, 24)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        on = self.isChecked()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#06b6d4") if on else QColor("#3b4352"))
        p.drawRoundedRect(QRectF(0, 2, self.width(), self.height() - 4), 10, 10)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(self.width() - 13 if on else 13, self.height() / 2), 8, 8)


class PowerButton(QAbstractButton):
    """Large round power button with a coloured ring that pulses while listening / speaking."""

    def __init__(self, size=150):
        super().__init__()
        self.setFixedSize(size, size)
        self.setCursor(Qt.PointingHandCursor)
        self._color = QColor("#6b7280")
        self._pulse = False
        self._phase = 0.0
        timer = QTimer(self)
        timer.timeout.connect(self._tick)
        timer.start(50)

    def set_state(self, color, pulse):
        self._color = QColor(color)
        self._pulse = pulse
        self.update()

    def _tick(self):
        if self._pulse:
            self._phase = (self._phase + 0.18) % (2 * math.pi)
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        r = self.width() / 2 - 10
        glow = QColor(self._color)
        glow.setAlpha(int(40 + 35 * math.sin(self._phase)) if self._pulse else 28)
        p.setPen(Qt.NoPen)
        p.setBrush(glow)
        p.drawEllipse(c, r + 8, r + 8)
        p.setBrush(QColor("#161a21"))
        ring = QColor(self._color)
        if self._pulse:
            ring.setAlpha(int(190 + 60 * math.sin(self._phase)))
        p.setPen(QPen(ring, 5))
        p.drawEllipse(c, r, r)
        p.setPen(QPen(self._color, 5, Qt.SolidLine, Qt.RoundCap))
        p.setBrush(Qt.NoBrush)
        icon = r * 0.42
        p.drawArc(QRectF(c.x() - icon, c.y() - icon, 2 * icon, 2 * icon), 120 * 16, 300 * 16)
        p.drawLine(QPointF(c.x(), c.y() - icon * 1.2), QPointF(c.x(), c.y() - icon * 0.1))


class MicMeter(QWidget):
    """Live microphone level bar with a smooth fall-off."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(10)
        self._v = 0.0
        timer = QTimer(self)
        timer.timeout.connect(self._decay)
        timer.start(40)

    def set_level(self, value):
        self._v = max(self._v, min(1.0, max(0.0, value)))
        self.update()

    def _decay(self):
        if self._v > 0.002:
            self._v *= 0.86
            self.update()

    def paintEvent(self, _event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#232a38"))
        p.drawRoundedRect(self.rect(), 5, 5)
        w = self.width() * self._v
        if w > 1:
            grad = QLinearGradient(0, 0, self.width(), 0)
            grad.setColorAt(0.0, QColor("#22c55e"))
            grad.setColorAt(0.7, QColor("#06b6d4"))
            grad.setColorAt(1.0, QColor("#f59e0b"))
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(0, 0, w, self.height()), 5, 5)


class Card(QFrame):
    """Rounded panel with an optional title and subtitle. Add content with card.body."""

    def __init__(self, title=None, subtitle=None):
        super().__init__()
        self.setObjectName("Card")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(18, 16, 18, 16)
        outer.setSpacing(10)
        if title:
            t = QLabel(title)
            t.setObjectName("CardTitle")
            outer.addWidget(t)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("Muted")
            s.setWordWrap(True)
            outer.addWidget(s)
        self.body = QVBoxLayout()
        self.body.setSpacing(10)
        outer.addLayout(self.body)
        outer.addStretch(1)   # keep titles aligned at the top when cards share a row


def row(label, widget, hint=None, label_width=170):
    """A labelled setting row: label on the left, control on the right."""
    box = QHBoxLayout()
    box.setSpacing(12)
    left = QVBoxLayout()
    left.setSpacing(1)
    name = QLabel(label)
    name.setFixedWidth(label_width)
    name.setWordWrap(True)
    left.addWidget(name)
    if hint:
        h = QLabel(hint)
        h.setObjectName("Muted")
        h.setWordWrap(True)
        h.setFixedWidth(label_width)
        h.setStyleSheet("font-size: 8.5pt;")
        left.addWidget(h)
    left.addStretch(1)
    box.addLayout(left)
    if isinstance(widget, Switch):
        box.addWidget(widget)
        box.addStretch(1)
    elif isinstance(widget, QWidget):
        box.addWidget(widget, 1)
    else:
        box.addLayout(widget, 1)
    return box


class LabeledSlider(QWidget):
    """Slider with a live value label, e.g. '175 wpm'."""

    def __init__(self, lo, hi, value, fmt="{}"):
        super().__init__()
        self.fmt = fmt
        self.slider = QSlider(Qt.Horizontal)
        self.slider.setRange(lo, hi)
        self.slider.setValue(value)
        self.label = QLabel(fmt.format(value))
        self.label.setFixedWidth(70)
        self.label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.slider.valueChanged.connect(lambda v: self.label.setText(self.fmt.format(v)))
        box = QHBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.addWidget(self.slider, 1)
        box.addWidget(self.label)

    def value(self):
        return self.slider.value()

    def setValue(self, v):
        self.slider.setValue(v)
        self.label.setText(self.fmt.format(v))
