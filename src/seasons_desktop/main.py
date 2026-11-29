from __future__ import annotations

import sys
import threading
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from .config import AppConfig, load_config, save_config
from .overlay import OverlayWindow
from .platform_linux import set_linux_autostart
from .platform_win import set_windows_autostart
from .ui_settings import SettingsDialog
from .weather import WeatherSnapshot, fallback_snapshot, fetch_weather


def _create_tray_icon() -> QIcon:
    icon_path = Path(__file__).resolve().parent.parent.parent / "assets" / "icon.png"
    if icon_path.exists():
        return QIcon(str(icon_path))
    pm = QPixmap(64, 64)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    # 4-quadrant seasonal badge
    p.setPen(QColor(255, 255, 255, 220))
    p.setBrush(QColor(92, 178, 255))  # Winter
    p.drawPie(4, 4, 56, 56, 90 * 16, 90 * 16)
    p.setBrush(QColor(255, 162, 198))  # Spring
    p.drawPie(4, 4, 56, 56, 0, 90 * 16)
    p.setBrush(QColor(255, 208, 64))  # Summer
    p.drawPie(4, 4, 56, 56, 270 * 16, 90 * 16)
    p.setBrush(QColor(232, 112, 42))  # Autumn
    p.drawPie(4, 4, 56, 56, 180 * 16, 90 * 16)
    p.end()
    return QIcon(pm)


class WeatherBridge(QObject):
    updated = Signal(object)


class SeasonsApp:
    def __init__(self, qt_app: QApplication):
        self.qt_app = qt_app
        self.cfg: AppConfig = load_config()
        self.snapshot: WeatherSnapshot = fallback_snapshot(self.cfg)

        self.overlay = OverlayWindow(self.cfg)
        self.overlay.sync_geometry()
        self.overlay.set_snapshot(self.snapshot)
        self.overlay.show()

        self.settings_window: Optional[SettingsDialog] = None
        self.bridge = WeatherBridge()
        self.bridge.updated.connect(self._on_weather_updated)

        self._setup_tray()

        self.sync_timer = QTimer()
        self.sync_timer.timeout.connect(self.refresh_weather_async)
        self._restart_sync_timer()

        self.refresh_weather_async()
        QTimer.singleShot(200, self._open_settings)

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(_create_tray_icon(), self.qt_app)
        self.tray.setToolTip("Seasons Desktop")

        menu = QMenu()
        self.status_action = QAction("Загрузка погоды...", menu)
        self.status_action.setEnabled(False)
        menu.addAction(self.status_action)
        menu.addSeparator()

        season_menu = menu.addMenu("Сезон")
        self.season_group = QActionGroup(season_menu)
        self._season_actions: dict[str, QAction] = {}
        for key, label in [
            ("auto", "Авто (по погоде)"),
            ("winter", "Зима ❄️"),
            ("spring", "Весна 🌸"),
            ("summer", "Лето ☀️"),
            ("autumn", "Осень 🍂"),
        ]:
            act = QAction(label, season_menu, checkable=True)
            act.setChecked(self.cfg.season_mode == key)
            act.triggered.connect(lambda _checked, k=key: self._set_season_mode(k))
            self.season_group.addAction(act)
            season_menu.addAction(act)
            self._season_actions[key] = act

        plow_action = QAction("Вызвать снегоуборщик 🚜", menu)
        plow_action.triggered.connect(self.overlay.trigger_snowplow)
        menu.addAction(plow_action)

        refresh_action = QAction("Обновить погоду сейчас", menu)
        refresh_action.triggered.connect(self.refresh_weather_async)
        menu.addAction(refresh_action)

        settings_action = QAction("Настройки...", menu)
        settings_action.triggered.connect(self._open_settings)
        menu.addAction(settings_action)

        menu.addSeparator()
        quit_action = QAction("Выход", menu)
        quit_action.triggered.connect(self.qt_app.quit)
        menu.addAction(quit_action)

        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self._on_tray_activated)
        self.tray.show()

    def _on_tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self._open_settings()

    def _restart_sync_timer(self) -> None:
        interval_ms = max(5, self.cfg.sync_interval_minutes) * 60_000
        self.sync_timer.start(interval_ms)

    def _set_season_mode(self, mode: str) -> None:
        self.cfg.season_mode = mode
        save_config(self.cfg)
        self.refresh_weather_async()

    def _open_settings(self) -> None:
        if self.settings_window is None:
            self.settings_window = SettingsDialog(self.cfg, self.snapshot, self._apply_config)
        else:
            self.settings_window.update_status(self.snapshot)
        self.settings_window.show()
        self.settings_window.raise_()
        self.settings_window.activateWindow()

    def _apply_config(self, new_cfg: AppConfig) -> None:
        self.cfg = new_cfg
        save_config(self.cfg)
        if self.cfg.season_mode in self._season_actions:
            self._season_actions[self.cfg.season_mode].setChecked(True)
        if sys.platform == "win32":
            set_windows_autostart(self.cfg.autostart)
        else:
            set_linux_autostart(self.cfg.autostart)
        self._restart_sync_timer()
        self.overlay.update()
        self.refresh_weather_async()

    def refresh_weather_async(self) -> None:
        def _worker():
            snap = fetch_weather(self.cfg)
            self.bridge.updated.emit(snap)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_weather_updated(self, snap: WeatherSnapshot) -> None:
        self.snapshot = snap
        self.overlay.set_snapshot(snap)
        if self.settings_window is not None:
            self.settings_window.update_status(snap)
        seasons_ru = {
            "winter": "Зима",
            "spring": "Весна",
            "summer": "Лето",
            "autumn": "Осень",
        }
        s_name = seasons_ru.get(snap.season, snap.season)
        self.status_action.setText(f"{self.cfg.city}: {s_name}, {snap.temperature_c:+.1f}°C")
        self.tray.setToolTip(
            f"Seasons Desktop — {self.cfg.city}\n{s_name}, {snap.temperature_c:+.1f}°C ({snap.source})"
        )


_SINGLE_INSTANCE_KEY = "seasons-desktop-single-instance"


def main() -> None:
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)

    # If another instance is already running, ask it to show its window and exit
    probe = QLocalSocket()
    probe.connectToServer(_SINGLE_INSTANCE_KEY)
    if probe.waitForConnected(250):
        probe.write(b"show")
        probe.waitForBytesWritten(250)
        probe.disconnectFromServer()
        sys.exit(0)

    QLocalServer.removeServer(_SINGLE_INSTANCE_KEY)
    server = QLocalServer(app)
    server.listen(_SINGLE_INSTANCE_KEY)

    controller = SeasonsApp(app)

    def _on_new_connection() -> None:
        conn = server.nextPendingConnection()
        if conn:
            conn.close()
        controller._open_settings()

    server.newConnection.connect(_on_new_connection)
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
