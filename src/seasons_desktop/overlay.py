from __future__ import annotations

import math
import random
import sys
from dataclasses import dataclass
from typing import Optional

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QApplication, QWidget

from .config import AppConfig
from .platform_win import attach_to_desktop_wallpaper_layer, make_click_through
from .weather import WeatherSnapshot


@dataclass
class Particle:
    x: float
    y: float
    vx: float
    vy: float
    size: float
    alpha: float
    angle: float
    spin: float
    phase: float
    kind: str  # "snow" | "leaf" | "petal" | "firefly" | "spray"
    color: QColor


class SkyWindow(QWidget):
    """Draws the real-time sun (and night moon/stars) behind desktop icons when supported."""

    def __init__(self, cfg: AppConfig):
        super().__init__()
        self.cfg = cfg
        self.snapshot: Optional[WeatherSnapshot] = None
        self._attached_behind_icons = False

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        if sys.platform != "win32":
            flags |= Qt.WindowType.WindowStaysOnBottomHint
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._stars = [
            (random.random(), random.uniform(0.03, 0.45), random.uniform(1.0, 2.4))
            for _ in range(45)
        ]

    def sync_geometry(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.geometry()
        self.setGeometry(geo)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        hwnd = int(self.winId())
        make_click_through(hwnd)
        if sys.platform == "win32" and self.cfg.sun_behind_icons and not self._attached_behind_icons:
            self._attached_behind_icons = attach_to_desktop_wallpaper_layer(hwnd)

    def set_snapshot(self, snapshot: WeatherSnapshot) -> None:
        self.snapshot = snapshot
        self.update()

    def paintEvent(self, _event) -> None:
        if not self.cfg.show_sun or not self.snapshot:
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w = self.width()
        h = self.height()
        snap = self.snapshot

        if snap.is_day:
            # Sun travels left -> right along an arc across the upper half of the desktop
            p = max(0.0, min(1.0, snap.sun_progress))
            sun_x = w * (0.08 + 0.84 * p)
            arc_top = h * 0.10
            arc_bottom = h * 0.48
            sun_y = arc_bottom - (arc_bottom - arc_top) * snap.sun_elevation

            # Cloud cover softens sun opacity
            cloud_factor = 1.0 - (snap.cloud_cover / 100.0) * 0.55
            alpha_scale = 0.85 * cloud_factor if self._attached_behind_icons else 0.45 * cloud_factor

            # Outer atmospheric glow
            glow_r = min(w, h) * 0.18
            glow = QRadialGradient(QPointF(sun_x, sun_y), glow_r)
            glow.setColorAt(0.0, QColor(255, 226, 130, int(170 * alpha_scale)))
            glow.setColorAt(0.45, QColor(255, 196, 85, int(75 * alpha_scale)))
            glow.setColorAt(1.0, QColor(255, 180, 60, 0))
            painter.setBrush(glow)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(sun_x, sun_y), glow_r, glow_r)

            # Sun disc
            disc_r = min(w, h) * 0.038
            disc = QRadialGradient(QPointF(sun_x, sun_y), disc_r)
            disc.setColorAt(0.0, QColor(255, 252, 225, int(240 * alpha_scale)))
            disc.setColorAt(0.75, QColor(255, 215, 105, int(220 * alpha_scale)))
            disc.setColorAt(1.0, QColor(255, 185, 65, int(120 * alpha_scale)))
            painter.setBrush(disc)
            painter.drawEllipse(QPointF(sun_x, sun_y), disc_r, disc_r)
        else:
            # Subtle night moon & stars
            alpha_scale = 0.65 if self._attached_behind_icons else 0.35
            painter.setPen(Qt.PenStyle.NoPen)
            for sx, sy, sr in self._stars:
                painter.setBrush(QColor(235, 242, 255, int(140 * alpha_scale)))
                painter.drawEllipse(QPointF(sx * w, sy * h), sr, sr)

            moon_x = w * 0.82
            moon_y = h * 0.16
            moon_r = min(w, h) * 0.028
            glow = QRadialGradient(QPointF(moon_x, moon_y), moon_r * 3.2)
            glow.setColorAt(0.0, QColor(200, 220, 255, int(90 * alpha_scale)))
            glow.setColorAt(1.0, QColor(200, 220, 255, 0))
            painter.setBrush(glow)
            painter.drawEllipse(QPointF(moon_x, moon_y), moon_r * 3.2, moon_r * 3.2)

            painter.setBrush(QColor(235, 242, 255, int(210 * alpha_scale)))
            painter.drawEllipse(QPointF(moon_x, moon_y), moon_r, moon_r)


class OverlayWindow(QWidget):
    """Main transparent click-through overlay for snow, snowplow, leaves, petals, and fireflies."""

    BIN_WIDTH = 8
    MAX_TASKBAR_SNOW = 22.0

    def __init__(self, cfg: AppConfig):
        super().__init__()
        self.cfg = cfg
        self.snapshot: Optional[WeatherSnapshot] = None

        flags = (
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowTransparentForInput
        )
        self.setWindowFlags(flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)

        self._particles: list[Particle] = []
        self._snow_bins: list[float] = []
        self._icon_snow: list[float] = []
        self._taskbar_y: int = 0
        self._taskbar_height: int = 48

        # Yellow snowplow state
        self._plow_active = False
        self._plow_x = -160.0
        self._plow_dir = 1  # 1 = left->right, -1 = right->left
        self._plow_speed = 165.0
        self._plow_wheel_angle = 0.0
        self._plow_cooldown = 0.0

        self._time = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(16)  # ~60 FPS

        self.sync_geometry()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        make_click_through(int(self.winId()))

    def sync_geometry(self) -> None:
        screen = QApplication.primaryScreen()
        if not screen:
            return
        geo = screen.geometry()
        avail = screen.availableGeometry()
        self.setGeometry(geo)

        # Detect taskbar at bottom (fallback to 48px if auto-hide or identical)
        bottom_bar = (geo.y() + geo.height()) - (avail.y() + avail.height())
        self._taskbar_height = bottom_bar if bottom_bar > 12 else 48
        self._taskbar_y = geo.height() - self._taskbar_height

        num_bins = max(1, (geo.width() // self.BIN_WIDTH) + 2)
        if len(self._snow_bins) != num_bins:
            self._snow_bins = [0.0] * num_bins

        # Subtle snow caps on typical desktop icon rows on the left side
        if not self._icon_snow:
            self._icon_snow = [0.0] * 14

    def set_snapshot(self, snapshot: WeatherSnapshot) -> None:
        self.snapshot = snapshot

    def trigger_snowplow(self) -> None:
        if self._plow_active:
            return
        self._plow_active = True
        self._plow_dir = 1 if random.random() < 0.7 else -1
        self._plow_x = -150.0 if self._plow_dir == 1 else self.width() + 150.0

    def _target_particle_count(self) -> int:
        if not self.snapshot:
            return 40
        season = self.snapshot.season
        intensity = self.snapshot.intensity
        if season == "winter":
            return int(45 + intensity * 145)
        if season == "autumn":
            return int(18 + intensity * 52)
        if season == "spring":
            return int(14 + intensity * 34)
        return int(12 + intensity * 26)

    def _spawn_particle(self, random_y: bool = False) -> Particle:
        w = max(800, self.width())
        h = max(600, self.height())
        season = self.snapshot.season if self.snapshot else "winter"
        wind_x = self.snapshot.wind_x if self.snapshot else 10.0

        x = random.uniform(-60, w + 60)
        y = random.uniform(0, h) if random_y else random.uniform(-40, -5)

        if season == "winter":
            size = random.uniform(2.2, 5.8)
            return Particle(
                x=x,
                y=y,
                vx=wind_x * random.uniform(0.5, 1.1) + random.uniform(-12, 12),
                vy=random.uniform(48, 115) * (0.65 + size / 10.0),
                size=size,
                alpha=random.uniform(0.55, 0.95),
                angle=0.0,
                spin=0.0,
                phase=random.uniform(0, math.tau),
                kind="snow",
                color=QColor(242, 248, 255),
            )
        if season == "autumn":
            palette = [
                QColor(224, 92, 36),
                QColor(238, 154, 34),
                QColor(186, 48, 36),
                QColor(214, 122, 28),
                QColor(168, 72, 26),
            ]
            return Particle(
                x=x,
                y=y,
                vx=wind_x * random.uniform(0.7, 1.3) + random.uniform(-22, 22),
                vy=random.uniform(42, 88),
                size=random.uniform(7.0, 13.5),
                alpha=random.uniform(0.78, 0.96),
                angle=random.uniform(0, 360),
                spin=random.uniform(-95, 95),
                phase=random.uniform(0, math.tau),
                kind="leaf",
                color=random.choice(palette),
            )
        if season == "spring":
            palette = [
                QColor(255, 206, 224),
                QColor(255, 228, 238),
                QColor(248, 186, 210),
            ]
            return Particle(
                x=x,
                y=y,
                vx=wind_x * 0.6 + random.uniform(-15, 18),
                vy=random.uniform(26, 54),
                size=random.uniform(4.5, 8.0),
                alpha=random.uniform(0.65, 0.90),
                angle=random.uniform(0, 360),
                spin=random.uniform(-70, 70),
                phase=random.uniform(0, math.tau),
                kind="petal",
                color=random.choice(palette),
            )

        # Summer: gentle warm fireflies / golden pollen
        return Particle(
            x=random.uniform(0, w),
            y=random.uniform(h * 0.15, h * 0.92),
            vx=random.uniform(-18, 18),
            vy=random.uniform(-14, 10),
            size=random.uniform(2.5, 4.8),
            alpha=random.uniform(0.35, 0.85),
            angle=0.0,
            spin=0.0,
            phase=random.uniform(0, math.tau),
            kind="firefly",
            color=QColor(255, 236, 130),
        )

    def _tick(self) -> None:
        dt = 0.016
        self._time += dt
        if self._plow_cooldown > 0:
            self._plow_cooldown = max(0.0, self._plow_cooldown - dt)

        w = max(800, self.width())
        h = max(600, self.height())
        season = self.snapshot.season if self.snapshot else "winter"

        # Maintain particle pool
        target = self._target_particle_count()
        while len(self._particles) < target:
            self._particles.append(self._spawn_particle(random_y=len(self._particles) < target // 2))

        # Update particles
        kept: list[Particle] = []
        for p in self._particles:
            if p.kind == "exhaust":
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.size += 7.0 * dt
                p.alpha -= 0.75 * dt
                if p.alpha > 0.04:
                    kept.append(p)
                continue

            if p.kind == "spray":
                p.vy += 420.0 * dt
                p.x += p.vx * dt
                p.y += p.vy * dt
                p.alpha -= 1.3 * dt
                if p.alpha > 0.05 and p.y < h:
                    kept.append(p)
                continue

            if p.kind == "firefly":
                p.x += (p.vx + math.sin(self._time * 1.6 + p.phase) * 14.0) * dt
                p.y += (p.vy + math.cos(self._time * 1.3 + p.phase) * 10.0) * dt
                if -20 <= p.x <= w + 20 and -20 <= p.y <= h + 20 and len(kept) < target:
                    kept.append(p)
                continue

            sway = math.sin(self._time * 2.1 + p.phase) * (24.0 if p.kind == "leaf" else 14.0)
            p.x += (p.vx + sway) * dt
            p.y += p.vy * dt
            p.angle += p.spin * dt

            # Wrap horizontally
            if p.x < -50:
                p.x = w + 45
            elif p.x > w + 50:
                p.x = -45

            # Check landing on taskbar top edge
            if p.y >= self._taskbar_y:
                if p.kind == "snow" and season == "winter":
                    idx = max(0, min(len(self._snow_bins) - 1, int(p.x // self.BIN_WIDTH)))
                    self._snow_bins[idx] = min(
                        self.MAX_TASKBAR_SNOW, self._snow_bins[idx] + p.size * 0.24
                    )
                    # Spread slightly to neighbors for smooth drifts
                    if idx > 0:
                        self._snow_bins[idx - 1] = min(
                            self.MAX_TASKBAR_SNOW, self._snow_bins[idx - 1] + p.size * 0.09
                        )
                    if idx + 1 < len(self._snow_bins):
                        self._snow_bins[idx + 1] = min(
                            self.MAX_TASKBAR_SNOW, self._snow_bins[idx + 1] + p.size * 0.09
                        )
                continue

            if len(kept) < target + 35:
                kept.append(p)

        self._particles = kept

        # Icon-grid snow accumulation (left 2 columns of desktop icons) & spring melting
        if season == "winter" and self.cfg.enable_icon_snow:
            grow = 0.35 * (self.snapshot.intensity if self.snapshot else 0.5) * dt
            for i in range(len(self._icon_snow)):
                self._icon_snow[i] = min(7.5, self._icon_snow[i] + grow * random.uniform(0.5, 1.3))
        else:
            # Spring / Summer / Autumn melt snow smoothly!
            melt_rate = 2.6 if season == "spring" else 4.0
            for i in range(len(self._snow_bins)):
                if self._snow_bins[i] > 0:
                    self._snow_bins[i] = max(0.0, self._snow_bins[i] - melt_rate * dt)
            for i in range(len(self._icon_snow)):
                if self._icon_snow[i] > 0:
                    self._icon_snow[i] = max(0.0, self._icon_snow[i] - (melt_rate * 0.6) * dt)

        # Trigger yellow snowplow automatically when taskbar snow builds up
        if (
            season == "winter"
            and self.cfg.show_snowplow
            and not self._plow_active
            and self._plow_cooldown <= 0
            and self._snow_bins
        ):
            avg_snow = sum(self._snow_bins) / len(self._snow_bins)
            if avg_snow >= 5.2:
                self.trigger_snowplow()

        # Move snowplow and clear snowdrifts
        if self._plow_active:
            self._plow_x += self._plow_dir * self._plow_speed * dt
            self._plow_wheel_angle += self._plow_dir * 420.0 * dt

            blade_x = self._plow_x + (54.0 if self._plow_dir == 1 else -54.0)
            b_idx = int(blade_x // self.BIN_WIDTH)
            cleared = 0.0
            for offset in range(-3, 4):
                idx = b_idx + offset
                if 0 <= idx < len(self._snow_bins) and self._snow_bins[idx] > 0.2:
                    cleared += self._snow_bins[idx]
                    self._snow_bins[idx] = 0.0

            # Exhaust puffs from snowplow pipe
            if random.random() < 0.25:
                self._particles.append(
                    Particle(
                        x=self._plow_x - 22.0 * self._plow_dir,
                        y=self._taskbar_y - 42.0,
                        vx=-self._plow_dir * random.uniform(12, 28),
                        vy=random.uniform(-34, -18),
                        size=random.uniform(3.0, 5.5),
                        alpha=0.45,
                        angle=0.0,
                        spin=0.0,
                        phase=0.0,
                        kind="exhaust",
                        color=QColor(210, 218, 228),
                    )
                )

            # Spawn flying snow spray when scooping snow
            if cleared > 1.5 and random.random() < 0.75:
                for _ in range(2):
                    self._particles.append(
                        Particle(
                            x=blade_x,
                            y=self._taskbar_y - 6,
                            vx=self._plow_dir * random.uniform(40, 120) + random.uniform(-30, 30),
                            vy=random.uniform(-145, -60),
                            size=random.uniform(2.0, 4.2),
                            alpha=0.95,
                            angle=0.0,
                            spin=0.0,
                            phase=0.0,
                            kind="spray",
                            color=QColor(245, 250, 255),
                        )
                    )

            if (self._plow_dir == 1 and self._plow_x > w + 160) or (
                self._plow_dir == -1 and self._plow_x < -160
            ):
                self._plow_active = False
                self._plow_cooldown = 8.0

        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # 1. Draw subtle snow caps on left-side desktop icon slots
        if self.cfg.enable_icon_snow:
            self._draw_icon_snow(painter)

        # 2. Draw taskbar snowdrifts
        self._draw_taskbar_snow(painter)

        # 3. Draw yellow snowplow on the taskbar
        if self._plow_active:
            self._draw_snowplow(painter, self._plow_x, self._taskbar_y, self._plow_dir)

        # 4. Draw falling particles (snow, leaves, petals, fireflies, spray)
        for p in self._particles:
            self._draw_particle(painter, p)

    def _draw_icon_snow(self, painter: QPainter) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        col_x = [26.0, 108.0]
        row_step = 94.0
        for idx, amount in enumerate(self._icon_snow):
            if amount <= 0.3:
                continue
            col = idx // 7
            row = idx % 7
            x = col_x[col % len(col_x)]
            y = 22.0 + row * row_step
            if y + 30 > self._taskbar_y:
                continue
            painter.setBrush(QColor(240, 247, 255, int(min(215, amount * 28))))
            painter.drawRoundedRect(QRectF(x, y, 48.0, amount), 4.0, 4.0)

    def _draw_taskbar_snow(self, painter: QPainter) -> None:
        if not self._snow_bins:
            return
        has_snow = any(v > 0.2 for v in self._snow_bins)
        if not has_snow:
            return

        path = QPainterPath()
        base_y = float(self._taskbar_y) + 2.0
        path.moveTo(0.0, base_y)
        prev_x = 0.0
        prev_y = base_y - self._snow_bins[0]
        path.lineTo(prev_x, prev_y)
        for i in range(1, len(self._snow_bins)):
            cx = i * self.BIN_WIDTH
            cy = base_y - self._snow_bins[i]
            mid_x = (prev_x + cx) * 0.5
            mid_y = (prev_y + cy) * 0.5
            path.quadTo(prev_x, prev_y, mid_x, mid_y)
            prev_x, prev_y = cx, cy
        path.lineTo(len(self._snow_bins) * self.BIN_WIDTH, base_y)
        path.closeSubpath()

        grad = QLinearGradient(0, base_y - self.MAX_TASKBAR_SNOW, 0, base_y)
        grad.setColorAt(0.0, QColor(252, 254, 255, 242))
        grad.setColorAt(0.6, QColor(232, 244, 255, 232))
        grad.setColorAt(1.0, QColor(204, 226, 246, 220))
        painter.setBrush(grad)
        painter.setPen(QPen(QColor(255, 255, 255, 160), 1.0))
        painter.drawPath(path)

    def _draw_snowplow(self, painter: QPainter, x: float, ground_y: float, direction: int) -> None:
        painter.save()
        painter.translate(x, ground_y)
        if direction == -1:
            painter.scale(-1.0, 1.0)

        # Headlight beam
        beam = QLinearGradient(34, -22, 125, -4)
        beam.setColorAt(0.0, QColor(255, 245, 175, 115))
        beam.setColorAt(1.0, QColor(255, 245, 175, 0))
        painter.setBrush(beam)
        painter.setPen(Qt.PenStyle.NoPen)
        beam_poly = QPainterPath()
        beam_poly.moveTo(34, -24)
        beam_poly.lineTo(125, -36)
        beam_poly.lineTo(125, 0)
        beam_poly.lineTo(34, -14)
        beam_poly.closeSubpath()
        painter.drawPath(beam_poly)

        # Rear hopper / body (yellow)
        painter.setBrush(QColor(244, 184, 18))
        painter.setPen(QPen(QColor(150, 105, 8), 1.4))
        painter.drawRoundedRect(QRectF(-44, -34, 44, 22), 3, 3)

        # Cab (brighter yellow)
        painter.setBrush(QColor(255, 202, 40))
        painter.drawRoundedRect(QRectF(0, -40, 32, 28), 4, 4)

        # Cab window
        painter.setBrush(QColor(168, 218, 245, 230))
        painter.setPen(QPen(QColor(80, 105, 125), 1.0))
        painter.drawRoundedRect(QRectF(6, -35, 20, 13), 2, 2)

        # Flashing orange beacon on roof
        beacon_on = math.sin(self._time * 12.0) > 0
        beacon_color = QColor(255, 125, 10) if beacon_on else QColor(180, 85, 10)
        painter.setBrush(beacon_color)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(QRectF(11, -46, 9, 6), 2, 2)
        if beacon_on:
            halo = QRadialGradient(QPointF(15.5, -43), 18)
            halo.setColorAt(0.0, QColor(255, 140, 20, 130))
            halo.setColorAt(1.0, QColor(255, 140, 20, 0))
            painter.setBrush(halo)
            painter.drawEllipse(QPointF(15.5, -43), 18, 18)

        # Front plow arm & steel blade
        painter.setPen(QPen(QColor(70, 78, 88), 3.0))
        painter.drawLine(QPointF(30, -16), QPointF(46, -12))

        blade = QPainterPath()
        blade.moveTo(44, -28)
        blade.quadTo(57, -14, 52, 0)
        blade.lineTo(44, 0)
        blade.closeSubpath()
        painter.setBrush(QColor(168, 178, 190))
        painter.setPen(QPen(QColor(90, 98, 108), 1.4))
        painter.drawPath(blade)

        # Wheels
        for wx in (-28.0, 16.0):
            painter.save()
            painter.translate(wx, -9.0)
            painter.setBrush(QColor(34, 38, 44))
            painter.setPen(QPen(QColor(20, 22, 26), 1.2))
            painter.drawEllipse(QPointF(0, 0), 9.0, 9.0)
            painter.rotate(self._plow_wheel_angle)
            painter.setBrush(QColor(215, 220, 225))
            painter.drawEllipse(QPointF(0, 0), 4.0, 4.0)
            painter.setPen(QPen(QColor(100, 106, 114), 1.2))
            painter.drawLine(QPointF(-4, 0), QPointF(4, 0))
            painter.drawLine(QPointF(0, -4), QPointF(0, 4))
            painter.restore()

        painter.restore()

    def _draw_particle(self, painter: QPainter, p: Particle) -> None:
        c = QColor(p.color)
        alpha = max(0, min(255, int(p.alpha * 255)))
        if p.kind == "firefly":
            pulse = 0.55 + 0.45 * math.sin(self._time * 3.8 + p.phase)
            c.setAlpha(int(alpha * pulse))
            glow = QRadialGradient(QPointF(p.x, p.y), p.size * 2.4)
            glow.setColorAt(0.0, c)
            glow.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
            painter.setBrush(glow)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(QPointF(p.x, p.y), p.size * 2.4, p.size * 2.4)
            return

        c.setAlpha(alpha)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(c)

        if p.kind in ("snow", "spray", "exhaust"):
            if p.kind == "snow" and p.size > 4.2:
                glow = QRadialGradient(QPointF(p.x, p.y), p.size * 1.4)
                glow.setColorAt(0.0, c)
                glow.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
                painter.setBrush(glow)
                painter.drawEllipse(QPointF(p.x, p.y), p.size * 1.4, p.size * 1.4)
            else:
                painter.drawEllipse(QPointF(p.x, p.y), p.size, p.size)
            return

        painter.save()
        painter.translate(p.x, p.y)
        painter.rotate(p.angle)
        if p.kind == "leaf":
            # 3D flutter squeeze + 5-lobed maple leaf silhouette
            flutter = 0.45 + 0.55 * abs(math.cos(self._time * 2.8 + p.phase))
            painter.scale(flutter, 1.0)
            s = p.size
            leaf = QPainterPath()
            leaf.moveTo(0, -s)
            leaf.lineTo(s * 0.25, -s * 0.45)
            leaf.lineTo(s * 0.85, -s * 0.50)
            leaf.lineTo(s * 0.48, -s * 0.05)
            leaf.lineTo(s * 0.72, s * 0.42)
            leaf.lineTo(s * 0.14, s * 0.35)
            leaf.lineTo(0, s * 0.95)
            leaf.lineTo(-s * 0.14, s * 0.35)
            leaf.lineTo(-s * 0.72, s * 0.42)
            leaf.lineTo(-s * 0.48, -s * 0.05)
            leaf.lineTo(-s * 0.85, -s * 0.50)
            leaf.lineTo(-s * 0.25, -s * 0.45)
            leaf.closeSubpath()
            painter.drawPath(leaf)
        else:  # 5-petal spring blossom
            s = p.size
            for k in range(5):
                painter.save()
                painter.rotate(k * 72.0)
                painter.drawEllipse(QPointF(0, -s * 0.45), s * 0.34, s * 0.48)
                painter.restore()
            painter.setBrush(QColor(255, 224, 130, alpha))
            painter.drawEllipse(QPointF(0, 0), s * 0.22, s * 0.22)
        painter.restore()
