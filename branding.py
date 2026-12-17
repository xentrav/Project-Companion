"""The Project Companion logo, drawn with Qt so it stays sharp at every size."""
from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPen, QPixmap


def draw_logo(p, rect):
    """Round badge: indigo-to-teal gradient with five white voice-wave bars."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    grad = QLinearGradient(rect.topLeft(), rect.bottomRight())
    grad.setColorAt(0.0, QColor("#4f46e5"))
    grad.setColorAt(1.0, QColor("#06b6d4"))
    p.setPen(Qt.NoPen)
    p.setBrush(grad)
    p.drawEllipse(rect)
    p.setBrush(QColor("white"))
    heights = [0.30, 0.55, 0.82, 0.55, 0.30]
    bar_w = rect.width() * 0.095
    gap = rect.width() * 0.07
    total = len(heights) * bar_w + (len(heights) - 1) * gap
    x = rect.center().x() - total / 2
    for h in heights:
        bar_h = rect.height() * h * 0.6
        p.drawRoundedRect(QRectF(x, rect.center().y() - bar_h / 2, bar_w, bar_h), bar_w / 2, bar_w / 2)
        x += bar_w + gap
    p.restore()


def logo_pixmap(size):
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    margin = size * 0.04
    draw_logo(p, QRectF(margin, margin, size - 2 * margin, size - 2 * margin))
    p.end()
    return pix


def logo_icon(badge_color=None):
    """The logo, optionally with a small state-coloured dot in the corner (used for the tray icon)."""
    size = 64
    pix = logo_pixmap(size)
    if badge_color:
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("white"), 4))
        p.setBrush(QColor(badge_color))
        p.drawEllipse(QPointF(size * 0.76, size * 0.76), size * 0.17, size * 0.17)
        p.end()
    return QIcon(pix)
