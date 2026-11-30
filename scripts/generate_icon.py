from __future__ import annotations

import math
import random
import sys
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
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

    bg_rect = QRectF(s * 0.04, s * 0.04, s * 0.92, s * 0.92)
    bg_grad = QLinearGradient(0, 0, s, s)
    bg_grad.setColorAt(0.0, QColor(24, 34, 56))
    bg_grad.setColorAt(1.0, QColor(14, 20, 34))
    p.setBrush(bg_grad)
    p.setPen(QPen(QColor(255, 255, 255, 38), s * 0.015))
    p.drawRoundedRect(bg_rect, s * 0.22, s * 0.22)

    ring_rect = QRectF(s * 0.14, s * 0.14, s * 0.72, s * 0.72)
    quads = [
        (90 * 16, 90 * 16, QColor(115, 198, 255, 215)),
        (0, 90 * 16, QColor(255, 174, 206, 215)),
        (270 * 16, 90 * 16, QColor(255, 214, 78, 225)),
        (180 * 16, 90 * 16, QColor(235, 118, 48, 220)),
    ]
    p.setPen(Qt.PenStyle.NoPen)
    for start, span, col in quads:
        p.setBrush(col)
        p.drawPie(ring_rect, start, span)

    p.setBrush(QColor(20, 28, 46))
    p.drawEllipse(QPointF(s * 0.5, s * 0.5), s * 0.23, s * 0.23)

    sun_glow = QRadialGradient(QPointF(s * 0.5, s * 0.46), s * 0.18)
    sun_glow.setColorAt(0.0, QColor(255, 240, 150, 230))
    sun_glow.setColorAt(0.6, QColor(255, 195, 70, 90))
    sun_glow.setColorAt(1.0, QColor(255, 180, 50, 0))
    p.setBrush(sun_glow)
    p.drawEllipse(QPointF(s * 0.5, s * 0.46), s * 0.18, s * 0.18)

    p.setBrush(QColor(255, 220, 95))
    p.drawEllipse(QPointF(s * 0.5, s * 0.46), s * 0.095, s * 0.095)

    p.setBrush(QColor(245, 250, 255, 235))
    for fx, fy, fr in [(0.31, 0.31, 0.025), (0.37, 0.25, 0.018), (0.25, 0.38, 0.018)]:
        p.drawEllipse(QPointF(s * fx, s * fy), s * fr, s * fr)

    p.setBrush(QColor(246, 188, 22))
    p.drawRoundedRect(QRectF(s * 0.36, s * 0.56, s * 0.22, s * 0.10), s * 0.02, s * 0.02)
    p.setBrush(QColor(175, 222, 248))
    p.drawRoundedRect(QRectF(s * 0.49, s * 0.575, s * 0.07, s * 0.045), s * 0.01, s * 0.01)
    blade = QPainterPath()
    blade.moveTo(s * 0.59, s * 0.58)
    blade.quadTo(s * 0.65, s * 0.63, s * 0.63, s * 0.68)
    blade.lineTo(s * 0.59, s * 0.68)
    blade.closeSubpath()
    p.setBrush(QColor(190, 200, 212))
    p.drawPath(blade)
    p.setBrush(QColor(30, 35, 44))
    p.drawEllipse(QPointF(s * 0.41, s * 0.67), s * 0.032, s * 0.032)
    p.drawEllipse(QPointF(s * 0.54, s * 0.67), s * 0.032, s * 0.032)

    p.end()
    return img


def render_banner(w: int, h: int, opaque: bool = True) -> QImage:
    fmt = QImage.Format.Format_RGB32 if opaque else QImage.Format.Format_ARGB32
    img = QImage(w, h, fmt)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Deep aurora night sky gradient
    sky = QLinearGradient(0, 0, w, h)
    sky.setColorAt(0.0, QColor(14, 21, 38))
    sky.setColorAt(0.55, QColor(24, 42, 74))
    sky.setColorAt(1.0, QColor(18, 28, 48))
    p.fillRect(0, 0, w, h, sky)

    # Aurora glow
    aurora = QRadialGradient(QPointF(w * 0.65, h * 0.28), w * 0.9)
    aurora.setColorAt(0.0, QColor(72, 178, 255, 75))
    aurora.setColorAt(0.5, QColor(150, 110, 255, 35))
    aurora.setColorAt(1.0, QColor(0, 0, 0, 0))
    p.setBrush(aurora)
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRect(0, 0, w, h)

    # Snowflakes
    rng = random.Random(42)
    for _ in range(48):
        fx = rng.uniform(6, w - 6)
        fy = rng.uniform(10, h * 0.78)
        fr = rng.uniform(1.0, 2.8)
        p.setBrush(QColor(235, 245, 255, rng.randint(100, 230)))
        p.drawEllipse(QPointF(fx, fy), fr, fr)

    # Snowy hills at bottom
    hill = QPainterPath()
    hill.moveTo(0, h * 0.76)
    hill.quadTo(w * 0.35, h * 0.68, w * 0.72, h * 0.77)
    hill.quadTo(w * 0.90, h * 0.80, w, h * 0.74)
    hill.lineTo(w, h)
    hill.lineTo(0, h)
    hill.closeSubpath()
    snow_grad = QLinearGradient(0, h * 0.70, 0, h)
    snow_grad.setColorAt(0.0, QColor(238, 246, 255))
    snow_grad.setColorAt(1.0, QColor(182, 206, 234))
    p.setBrush(snow_grad)
    p.drawPath(hill)

    # Pine tree silhouettes
    for tx, ty, ts in [(w * 0.18, h * 0.74, 0.9), (w * 0.80, h * 0.75, 1.05)]:
        p.setBrush(QColor(28, 52, 76))
        tree = QPainterPath()
        tree.moveTo(tx, ty - 38 * ts)
        tree.lineTo(tx + 16 * ts, ty)
        tree.lineTo(tx - 16 * ts, ty)
        tree.closeSubpath()
        p.drawPath(tree)

    # Mini yellow snowplow on the snow hill
    px, py = w * 0.44, h * 0.84
    p.setBrush(QColor(246, 188, 22))
    p.drawRoundedRect(QRectF(px - 22, py - 18, 34, 14), 3, 3)
    p.setBrush(QColor(175, 222, 248))
    p.drawRoundedRect(QRectF(px - 2, py - 15, 11, 7), 2, 2)
    p.setBrush(QColor(255, 125, 10))
    p.drawEllipse(QPointF(px + 2, py - 21), 3, 3)
    p.setBrush(QColor(32, 36, 44))
    p.drawEllipse(QPointF(px - 14, py - 3), 5, 5)
    p.drawEllipse(QPointF(px + 4, py - 3), 5, 5)

    # Branding text at top
    p.setPen(QColor(245, 250, 255))
    f1 = QFont("Segoe UI", 14, QFont.Weight.Bold)
    p.setFont(f1)
    p.drawText(QRectF(12, 22, w - 24, 30), Qt.AlignmentFlag.AlignCenter, "SEASONS")
    f2 = QFont("Segoe UI", 10, QFont.Weight.Medium)
    p.setFont(f2)
    p.setPen(QColor(138, 188, 255))
    p.drawText(QRectF(12, 48, w - 24, 24), Qt.AlignmentFlag.AlignCenter, "DESKTOP EDITION")

    p.end()
    return img


def main() -> None:
    _app = QGuiApplication(sys.argv)
    assets_dir = Path(__file__).resolve().parent.parent / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    icon_img = render_icon(256)
    icon_img.save(str(assets_dir / "icon.png"), "PNG")
    icon_img.save(str(assets_dir / "icon.ico"), "ICO")

    small_img = render_icon(55).convertToFormat(QImage.Format.Format_RGB32)
    small_img.save(str(assets_dir / "wizard_small.bmp"), "BMP")

    large_img = render_banner(164, 314, opaque=True)
    large_img.save(str(assets_dir / "wizard_large.bmp"), "BMP")

    banner_img = render_banner(220, 420, opaque=False)
    banner_img.save(str(assets_dir / "installer_banner.png"), "PNG")
    print("Generated all icons and installer banners in", assets_dir)


if __name__ == "__main__":
    main()
