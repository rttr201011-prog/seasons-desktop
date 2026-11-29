from __future__ import annotations

import math
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)


def render_icon(size: int = 256) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)

    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    s = float(size)

    # Rounded dark-sky squircle background
    bg_rect = QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92)
    bg_grad = QLinearGradient(0, 0, s, s)
    bg_grad.setColorAt(0.0, QColor(24, 34, 56))
    bg_grad.setColorAt(1.0, QColor(14, 20, 34))
    p.setBrush(bg_grad)
    p.setPen(QPen(QColor(255, 255, 255, 38), s * 0.015))
    p.drawRoundedRect(bg_rect, s * 0.22, s * 0.22)

    # 4 subtle seasonal quadrants inside a ring
    ring_rect = QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72)
    quads = [
        (90 * 16, 90 * 16, QColor(115, 198, 255, 215)),   # Winter (top-left)
        (0, 90 * 16, QColor(255, 174, 206, 215)),         # Spring (top-right)
        (270 * 16, 90 * 16, QColor(255, 214, 78, 225)),   # Summer (bottom-right)
        (180 * 16, 90 * 16, QColor(235, 118, 48, 220)),   # Autumn (bottom-left)
    ]
    p.setPen(Qt.PenStyle.NoPen)
    for start, span, col in quads:
        p.setBrush(col)
        p.drawPie(ring_rect, start, span)

    # Inner dark circle to turn quadrants into a vibrant seasonal ring
    inner_r = s * 0.23
    p.setBrush(QColor(20, 28, 46))
    p.drawEllipse(QPointF(s * 0.5, s * 0.5), inner_r, inner_r)

    # Glowing sun in the center
    sun_glow = QRadialGradient(QPointF(s * 0.5, s * 0.46), s * 0.18)
    sun_glow.setColorAt(0.0, QColor(255, 240, 150, 230))
    sun_glow.setColorAt(0.6, QColor(255, 195, 70, 90))
    sun_glow.setColorAt(1.0, QColor(255, 180, 50, 0))
    p.setBrush(sun_glow)
    p.drawEllipse(QPointF(s * 0.5, s * 0.46), s * 0.18, s * 0.18)

    p.setBrush(QColor(255, 220, 95))
    p.drawEllipse(QPointF(s * 0.5, s * 0.46), s * 0.095, s * 0.095)

    # Crisp snowflakes in top-left & snowbank at bottom
    p.setBrush(QColor(245, 250, 255, 235))
    for fx, fy, fr in [(0.31, 0.31, 0.025), (0.37, 0.25, 0.018), (0.25, 0.38, 0.018)]:
        p.drawEllipse(QPointF(s * fx, s * fy), s * fr, s * fr)

    # Mini yellow snowplow silhouette at bottom center
    p.setBrush(QColor(246, 188, 22))
    p.drawRoundedRect(QRectF(s * 0.36, s * 0.56, s * 0.22, s * 0.10), s * 0.02, s * 0.02)
    p.setBrush(QColor(175, 222, 248))
    p.drawRoundedRect(QRectF(s * 0.49, s * 0.575, s * 0.07, s * 0.045), s * 0.01, s * 0.01)
    # Plow blade
    blade = QPainterPath()
    blade.moveTo(s * 0.59, s * 0.58)
    blade.quadTo(s * 0.65, s * 0.63, s * 0.63, s * 0.68)
    blade.lineTo(s * 0.59, s * 0.68)
    blade.closeSubpath()
    p.setBrush(QColor(190, 200, 212))
    p.drawPath(blade)
    # Wheels
    p.setBrush(QColor(30, 35, 44))
    p.drawEllipse(QPointF(s * 0.41, s * 0.67), s * 0.032, s * 0.032)
    p.drawEllipse(QPointF(s * 0.54, s * 0.67), s * 0.032, s * 0.032)

    p.end()
    return img


def main() -> None:
    _app = QGuiApplication(sys.argv)
    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    img = render_icon(256)
    img.save(str(assets_dir / "icon.png"), "PNG")
    img.save(str(assets_dir / "icon.ico"), "ICO")
    print("Generated:", assets_dir / "icon.png", assets_dir / "icon.ico")


if __name__ == "__main__":
    main()
