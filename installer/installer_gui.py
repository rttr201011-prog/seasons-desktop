from __future__ import annotations

import json
import os
import plistlib
import random
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from PySide6.QtCore import QPoint, QPointF, Qt, QThread, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QRadialGradient
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

TEXTS = {
    "ru": {
        "title": "Seasons Desktop — Установка",
        "subtitle": "SEASONS DESKTOP • v0.3",
        "lang": "Язык:",
        "welcome_h": "Добро пожаловать в Seasons Desktop",
        "welcome_p": (
            "Живой оверлей рабочего стола: снег и жёлтый снегоуборщик зимой, "
            "таяние снега и лепестки весной, светлячки летом и листопад осенью."
        ),
        "dir_label": "Папка установки:",
        "browse": "Обзор...",
        "chk_shortcut": "Создать ярлык на рабочем столе",
        "chk_autostart": "Запускать автоматически при входе в систему",
        "chk_launch": "Запустить Seasons Desktop после установки",
        "btn_install": "Установить",
        "btn_cancel": "Отмена",
        "installing_h": "Установка Seasons Desktop...",
        "installing_p": "Копирование файлов и создание ярлыков ({done}/{total})...",
        "done_h": "Готово! Приложение установлено",
        "done_p": "Seasons Desktop успешно установлен в выбранную папку.",
        "btn_finish": "Готово",
        "err_title": "Ошибка установки",
    },
    "en": {
        "title": "Seasons Desktop — Setup",
        "subtitle": "SEASONS DESKTOP • v0.3",
        "lang": "Language:",
        "welcome_h": "Welcome to Seasons Desktop",
        "welcome_p": (
            "Living desktop overlay: falling snow & yellow snowplow in winter, "
            "melting snow & petals in spring, fireflies in summer, and maple leaves in autumn."
        ),
        "dir_label": "Install folder:",
        "browse": "Browse...",
        "chk_shortcut": "Create Desktop shortcut",
        "chk_autostart": "Launch automatically on login",
        "chk_launch": "Launch Seasons Desktop after setup",
        "btn_install": "Install",
        "btn_cancel": "Cancel",
        "installing_h": "Installing Seasons Desktop...",
        "installing_p": "Extracting files and creating shortcuts ({done}/{total})...",
        "done_h": "Installation Complete!",
        "done_p": "Seasons Desktop has been installed to the selected folder.",
        "btn_finish": "Finish",
        "err_title": "Installation Error",
    },
}


def resource_root() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)
    return Path(__file__).resolve().parent.parent


def default_install_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / "Seasons Desktop"
    if sys.platform == "darwin":
        return Path("/Applications")
    return Path.home() / "Applications" / "SeasonsDesktop"


class AnimatedBanner(QWidget):
    """Left-side repack artwork panel with live falling snow & glowing beacon."""

    def __init__(self, banner_path: Path, parent=None):
        super().__init__(parent)
        self.setFixedSize(230, 460)
        self._bg = QPixmap(str(banner_path)).scaled(
            230, 460, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation
        ) if banner_path.exists() else QPixmap()
        self._flakes = [
            [random.uniform(0, 230), random.uniform(0, 460), random.uniform(1.2, 3.2), random.uniform(24, 52)]
            for _ in range(36)
        ]
        self._t = 0.0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._step)
        self._timer.start(30)

    def _step(self) -> None:
        self._t += 0.03
        for f in self._flakes:
            f[1] += f[3] * 0.03
            f[0] += 8.0 * 0.03
            if f[1] > 465:
                f[1] = -5.0
                f[0] = random.uniform(0, 230)
            if f[0] > 235:
                f[0] = -5.0
        self.update()

    def paintEvent(self, _event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not self._bg.isNull():
            p.drawPixmap(0, 0, self._bg)
        else:
            p.fillRect(self.rect(), QColor(16, 24, 42))

        p.setPen(Qt.PenStyle.NoPen)
        for fx, fy, fr, _ in self._flakes:
            p.setBrush(QColor(240, 248, 255, 185))
            p.drawEllipse(QPointF(fx, fy), fr, fr)

        # Subtle pulsing beacon glow over the snowplow
        pulse = 0.5 + 0.5 * abs(self._t % 1.0 - 0.5) * 2.0
        glow = QRadialGradient(QPointF(105, 365), 24)
        glow.setColorAt(0.0, QColor(255, 145, 25, int(130 * pulse)))
        glow.setColorAt(1.0, QColor(255, 145, 25, 0))
        p.setBrush(glow)
        p.drawEllipse(QPointF(105, 365), 24, 24)


class InstallWorker(QThread):
    progress = Signal(int, int, int)  # pct, done, total
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(
        self,
        payload_dir: Path,
        target_dir: Path,
        lang: str,
        create_shortcut: bool,
        autostart: bool,
    ):
        super().__init__()
        self.payload_dir = payload_dir
        self.target_dir = target_dir
        self.lang = lang
        self.create_shortcut = create_shortcut
        self.autostart = autostart

    def run(self) -> None:
        try:
            self.progress.emit(5, 0, 1)
            if sys.platform == "darwin":
                archive = self.payload_dir / "app.tar.gz"
                app_src = self.payload_dir / "Seasons Desktop.app"
                self.target_dir.mkdir(parents=True, exist_ok=True)
                app_dst = self.target_dir / "Seasons Desktop.app"
                if app_dst.exists():
                    shutil.rmtree(app_dst)
                if archive.exists():
                    with tarfile.open(archive, "r:gz") as tf:
                        tf.extractall(self.target_dir)
                elif app_src.exists():
                    shutil.copytree(app_src, app_dst)
                else:
                    raise FileNotFoundError(f"Payload not found in {self.payload_dir}")
                exe_path = app_dst / "Contents" / "MacOS" / "Seasons Desktop"
            else:
                if not self.payload_dir.exists():
                    raise FileNotFoundError(f"Payload not found: {self.payload_dir}")
                self.target_dir.mkdir(parents=True, exist_ok=True)
                files = [p for p in self.payload_dir.rglob("*") if p.is_file()]
                total = max(1, len(files))
                for idx, src_file in enumerate(files, 1):
                    rel = src_file.relative_to(self.payload_dir)
                    dst_file = self.target_dir / rel
                    dst_file.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_file, dst_file)
                    if idx % 8 == 0 or idx == total:
                        self.progress.emit(5 + int(85 * idx / total), idx, total)
                exe_name = "SeasonsDesktop.exe" if sys.platform == "win32" else "SeasonsDesktop"
                exe_path = self.target_dir / exe_name
                if sys.platform != "win32" and exe_path.exists():
                    exe_path.chmod(0o755)

            self.progress.emit(95, 1, 1)
            self._save_initial_language()
            if self.create_shortcut:
                self._create_shortcut(exe_path)
            if self.autostart:
                self._configure_autostart(exe_path)

            self.progress.emit(100, 1, 1)
            self.finished_ok.emit(str(exe_path))
        except Exception as exc:
            self.failed.emit(str(exc))

    def _save_initial_language(self) -> None:
        if sys.platform == "win32":
            cfg_dir = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "SeasonsDesktop"
        else:
            cfg_dir = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "seasons-desktop"
        cfg_dir.mkdir(parents=True, exist_ok=True)
        cfg_file = cfg_dir / "config.json"
        data = {}
        if cfg_file.exists():
            try:
                data = json.loads(cfg_file.read_text(encoding="utf-8"))
            except Exception:
                data = {}
        data["language"] = self.lang
        cfg_file.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")

    def _create_shortcut(self, exe_path: Path) -> None:
        if sys.platform == "win32":
            icon_ico = resource_root() / "assets" / "icon.ico"
            icon_dst = self.target_dir / "icon.ico"
            if icon_ico.exists():
                shutil.copy2(icon_ico, icon_dst)
            desktop_lnk = Path.home() / "Desktop" / "Seasons Desktop.lnk"
            start_menu_dir = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
            start_menu_dir.mkdir(parents=True, exist_ok=True)
            start_lnk = start_menu_dir / "Seasons Desktop.lnk"
            ps_lines = ["$ws = New-Object -ComObject WScript.Shell"]
            for lnk in (desktop_lnk, start_lnk):
                ps_lines.append(f'$s = $ws.CreateShortcut("{lnk}")')
                ps_lines.append(f'$s.TargetPath = "{exe_path}"')
                ps_lines.append(f'$s.WorkingDirectory = "{exe_path.parent}"')
                if icon_dst.exists():
                    ps_lines.append(f'$s.IconLocation = "{icon_dst}"')
                ps_lines.append("$s.Save()")
            subprocess.run(["powershell", "-NoProfile", "-Command", "; ".join(ps_lines)], check=False)
        elif sys.platform != "darwin":
            apps_dir = Path.home() / ".local" / "share" / "applications"
            apps_dir.mkdir(parents=True, exist_ok=True)
            icon_src = resource_root() / "assets" / "icon.png"
            icon_dst = self.target_dir / "icon.png"
            if icon_src.exists():
                shutil.copy2(icon_src, icon_dst)
            entry = (
                "[Desktop Entry]\n"
                "Type=Application\n"
                "Name=Seasons Desktop\n"
                f'Exec="{exe_path}"\n'
                f"Icon={icon_dst}\n"
                "Terminal=false\n"
                "Categories=Utility;\n"
            )
            (apps_dir / "seasons-desktop.desktop").write_text(entry, encoding="utf-8")
            desktop_file = Path.home() / "Desktop" / "seasons-desktop.desktop"
            if desktop_file.parent.exists():
                desktop_file.write_text(entry, encoding="utf-8")
                desktop_file.chmod(0o755)

    def _configure_autostart(self, exe_path: Path) -> None:
        if sys.platform == "win32":
            import winreg

            key_path = r"Software\Microsoft\Windows\CurrentVersion\Run"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, "SeasonsDesktop", 0, winreg.REG_SZ, f'"{exe_path}"')
        elif sys.platform == "darwin":
            agents = Path.home() / "Library" / "LaunchAgents"
            agents.mkdir(parents=True, exist_ok=True)
            plist = {
                "Label": "com.seasonsdesktop.app",
                "ProgramArguments": [str(exe_path)],
                "RunAtLoad": True,
                "KeepAlive": False,
            }
            with (agents / "com.seasonsdesktop.app.plist").open("wb") as fp:
                plistlib.dump(plist, fp)
        else:
            autostart = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "autostart"
            autostart.mkdir(parents=True, exist_ok=True)
            (autostart / "seasons-desktop.desktop").write_text(
                f"[Desktop Entry]\nType=Application\nName=Seasons Desktop\nExec=\"{exe_path}\"\nTerminal=false\n",
                encoding="utf-8",
            )


class InstallerWindow(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(730, 460)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        root = resource_root()
        icon_path = root / "assets" / "icon.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self._drag_pos: QPoint | None = None
        self.setStyleSheet(
            """
            QWidget#InstallerRoot {
                background: #101520; color: #e8eef8; font-size: 13px;
                border: 1px solid #2b3854;
            }
            QLabel { color: #d6e1f4; background: transparent; }
            QLineEdit, QComboBox {
                background: #1a2132; color: #f4f7fc; border: 1px solid #2e3c58;
                border-radius: 6px; padding: 6px 9px;
            }
            QPushButton {
                background: #222d44; color: #eef4ff; border: 1px solid #354566;
                border-radius: 6px; padding: 7px 16px; font-weight: 600;
            }
            QPushButton:hover { background: #2d3c5a; }
            QPushButton#WinBtn {
                background: transparent; border: none; color: #96a8c8;
                padding: 4px 10px; font-size: 14px;
            }
            QPushButton#WinBtn:hover { background: #263148; color: #ffffff; }
            QPushButton#CloseBtn {
                background: transparent; border: none; color: #96a8c8;
                padding: 4px 10px; font-size: 14px;
            }
            QPushButton#CloseBtn:hover { background: #c93b4b; color: #ffffff; }
            QCheckBox { color: #d6e1f4; spacing: 8px; background: transparent; }
            QProgressBar {
                background: #1a2132; border: 1px solid #2e3c58; border-radius: 7px;
                text-align: center; height: 24px; color: #ffffff; font-weight: 600;
            }
            QProgressBar::chunk {
                background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #2b6df0, stop:1 #58a6ff);
                border-radius: 6px;
            }
            """
        )
        self.setObjectName("InstallerRoot")

        outer = QHBoxLayout(self)
        outer.setContentsMargins(1, 1, 1, 1)
        outer.setSpacing(0)

        # Left animated banner
        outer.addWidget(AnimatedBanner(root / "assets" / "installer_banner.png"))

        # Right panel
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(24, 12, 18, 22)

        # Custom title bar + language selector
        top_bar = QHBoxLayout()
        self.brand_lbl = QLabel(TEXTS["ru"]["subtitle"])
        self.brand_lbl.setStyleSheet("color: #6b84b0; font-size: 11px; font-weight: 700; letter-spacing: 1px;")
        top_bar.addWidget(self.brand_lbl)
        top_bar.addStretch()

        self.lang_lbl = QLabel()
        self.lang_lbl.setStyleSheet("color: #8fa4c8; font-size: 12px;")
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Русский", "ru")
        self.lang_combo.addItem("English", "en")
        top_bar.addWidget(self.lang_lbl)
        top_bar.addWidget(self.lang_combo)
        top_bar.addSpacing(8)

        min_btn = QPushButton("—")
        min_btn.setObjectName("WinBtn")
        min_btn.clicked.connect(self.showMinimized)
        close_btn = QPushButton("✕")
        close_btn.setObjectName("CloseBtn")
        close_btn.clicked.connect(self.close)
        top_bar.addWidget(min_btn)
        top_bar.addWidget(close_btn)
        right_layout.addLayout(top_bar)

        self.stack = QStackedWidget()
        right_layout.addWidget(self.stack, 1)

        # Page 0: Config
        p0 = QWidget()
        p0_l = QVBoxLayout(p0)
        p0_l.setContentsMargins(0, 14, 6, 0)
        self.welcome_h = QLabel()
        self.welcome_h.setStyleSheet("font-size: 20px; font-weight: 700; color: #ffffff;")
        self.welcome_p = QLabel()
        self.welcome_p.setWordWrap(True)
        self.welcome_p.setStyleSheet("color: #a6b7d4; line-height: 1.35;")
        p0_l.addWidget(self.welcome_h)
        p0_l.addWidget(self.welcome_p)
        p0_l.addSpacing(14)

        self.dir_label = QLabel()
        p0_l.addWidget(self.dir_label)
        dir_row = QHBoxLayout()
        self.dir_edit = QLineEdit(str(default_install_dir()))
        self.browse_btn = QPushButton()
        dir_row.addWidget(self.dir_edit)
        dir_row.addWidget(self.browse_btn)
        p0_l.addLayout(dir_row)
        p0_l.addSpacing(12)

        self.chk_shortcut = QCheckBox()
        self.chk_shortcut.setChecked(True)
        self.chk_autostart = QCheckBox()
        self.chk_launch = QCheckBox()
        self.chk_launch.setChecked(True)
        p0_l.addWidget(self.chk_shortcut)
        p0_l.addWidget(self.chk_autostart)
        p0_l.addWidget(self.chk_launch)
        p0_l.addStretch()

        p0_btns = QHBoxLayout()
        p0_btns.addStretch()
        self.cancel_btn = QPushButton()
        self.install_btn = QPushButton()
        self.install_btn.setStyleSheet(
            "background: #2b6df0; border-color: #4c86ff; color: #ffffff; padding: 8px 24px;"
        )
        p0_btns.addWidget(self.cancel_btn)
        p0_btns.addWidget(self.install_btn)
        p0_l.addLayout(p0_btns)
        self.stack.addWidget(p0)

        # Page 1: Installing
        p1 = QWidget()
        p1_l = QVBoxLayout(p1)
        p1_l.addStretch()
        self.inst_h = QLabel()
        self.inst_h.setStyleSheet("font-size: 18px; font-weight: 700; color: #ffffff;")
        self.inst_p = QLabel()
        self.inst_p.setWordWrap(True)
        self.inst_p.setStyleSheet("color: #a6b7d4;")
        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        p1_l.addWidget(self.inst_h)
        p1_l.addWidget(self.inst_p)
        p1_l.addSpacing(16)
        p1_l.addWidget(self.prog_bar)
        p1_l.addStretch()
        self.stack.addWidget(p1)

        # Page 2: Done
        p2 = QWidget()
        p2_l = QVBoxLayout(p2)
        p2_l.addStretch()
        self.done_h = QLabel()
        self.done_h.setStyleSheet("font-size: 20px; font-weight: 700; color: #7ee787;")
        self.done_p = QLabel()
        self.done_p.setWordWrap(True)
        self.done_p.setStyleSheet("color: #a6b7d4;")
        p2_l.addWidget(self.done_h)
        p2_l.addWidget(self.done_p)
        p2_l.addStretch()
        p2_btns = QHBoxLayout()
        p2_btns.addStretch()
        self.finish_btn = QPushButton()
        self.finish_btn.setStyleSheet(
            "background: #2b6df0; border-color: #4c86ff; color: #ffffff; padding: 8px 26px;"
        )
        p2_btns.addWidget(self.finish_btn)
        p2_l.addLayout(p2_btns)
        self.stack.addWidget(p2)

        outer.addWidget(right, 1)

        self._installed_exe: str = ""
        self._worker: InstallWorker | None = None

        self.lang_combo.currentIndexChanged.connect(self._retranslate)
        self.browse_btn.clicked.connect(self._browse)
        self.cancel_btn.clicked.connect(self.close)
        self.install_btn.clicked.connect(self._start_install)
        self.finish_btn.clicked.connect(self._finish)

        self._retranslate()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, _event) -> None:
        self._drag_pos = None

    def _lang(self) -> str:
        return self.lang_combo.currentData() or "ru"

    def _retranslate(self) -> None:
        t = TEXTS[self._lang()]
        self.setWindowTitle(t["title"])
        self.brand_lbl.setText(t["subtitle"])
        self.lang_lbl.setText(t["lang"])
        self.welcome_h.setText(t["welcome_h"])
        self.welcome_p.setText(t["welcome_p"])
        self.dir_label.setText(t["dir_label"])
        self.browse_btn.setText(t["browse"])
        self.chk_shortcut.setText(t["chk_shortcut"])
        self.chk_autostart.setText(t["chk_autostart"])
        self.chk_launch.setText(t["chk_launch"])
        self.install_btn.setText(t["btn_install"])
        self.cancel_btn.setText(t["btn_cancel"])
        self.inst_h.setText(t["installing_h"])
        self.inst_p.setText(t["installing_p"].format(done=0, total=1))
        self.done_h.setText(t["done_h"])
        self.done_p.setText(t["done_p"])
        self.finish_btn.setText(t["btn_finish"])

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, TEXTS[self._lang()]["dir_label"], self.dir_edit.text())
        if chosen:
            self.dir_edit.setText(chosen)

    def _start_install(self) -> None:
        self.stack.setCurrentIndex(1)
        self.lang_combo.setEnabled(False)
        payload = resource_root() / "payload"
        target = Path(self.dir_edit.text().strip() or str(default_install_dir()))
        self._worker = InstallWorker(
            payload_dir=payload,
            target_dir=target,
            lang=self._lang(),
            create_shortcut=self.chk_shortcut.isChecked(),
            autostart=self.chk_autostart.isChecked(),
        )
        self._worker.progress.connect(self._on_progress)
        self._worker.finished_ok.connect(self._on_done)
        self._worker.failed.connect(self._on_fail)
        self._worker.start()

    def _on_progress(self, pct: int, done: int, total: int) -> None:
        self.prog_bar.setValue(pct)
        self.inst_p.setText(TEXTS[self._lang()]["installing_p"].format(done=done, total=total))

    def _on_done(self, exe_path: str) -> None:
        self._installed_exe = exe_path
        self.stack.setCurrentIndex(2)

    def _on_fail(self, err: str) -> None:
        QMessageBox.critical(self, TEXTS[self._lang()]["err_title"], err)
        self.lang_combo.setEnabled(True)
        self.stack.setCurrentIndex(0)

    def _finish(self) -> None:
        if self.chk_launch.isChecked() and self._installed_exe:
            try:
                subprocess.Popen([self._installed_exe], start_new_session=True)
            except Exception:
                pass
        self.close()


def main() -> None:
    app = QApplication(sys.argv)
    win = InstallerWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
