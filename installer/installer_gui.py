from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from PySide6.QtCore import Qt, QThread, Signal
from PySide6.QtGui import QIcon, QPixmap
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
        "title": "Установка Seasons Desktop",
        "lang": "Язык:",
        "welcome_h": "Добро пожаловать в Seasons Desktop",
        "welcome_p": (
            "Живой оверлей рабочего стола: снег и жёлтый снегоуборщик зимой, "
            "таяние и лепестки весной, светлячки летом и листопад осенью."
        ),
        "dir_label": "Папка установки:",
        "browse": "Обзор...",
        "chk_shortcut": "Создать ярлык на рабочем столе",
        "chk_autostart": "Запускать автоматически при входе в систему",
        "chk_launch": "Запустить Seasons Desktop после установки",
        "btn_install": "Установить",
        "btn_cancel": "Отмена",
        "installing_h": "Установка файлов...",
        "installing_p": "Копирование файлов и настройка ярлыков. Пожалуйста, подождите.",
        "done_h": "Установка завершена!",
        "done_p": "Seasons Desktop успешно установлен в выбранную папку.",
        "btn_finish": "Готово",
        "err_title": "Ошибка установки",
    },
    "en": {
        "title": "Seasons Desktop Setup",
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
        "installing_h": "Installing files...",
        "installing_p": "Copying application files and creating shortcuts. Please wait.",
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


class InstallWorker(QThread):
    progress = Signal(int)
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
            self.progress.emit(10)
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
                    if idx % 10 == 0 or idx == total:
                        self.progress.emit(10 + int(75 * idx / total))
                exe_name = "SeasonsDesktop.exe" if sys.platform == "win32" else "SeasonsDesktop"
                exe_path = self.target_dir / exe_name
                if sys.platform != "win32" and exe_path.exists():
                    exe_path.chmod(0o755)

            self.progress.emit(90)
            self._save_initial_language()
            if self.create_shortcut:
                self._create_shortcut(exe_path)
            if self.autostart:
                self._configure_autostart(exe_path)

            self.progress.emit(100)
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
            desktop = Path.home() / "Desktop" / "Seasons Desktop.lnk"
            ps = (
                "$ws = New-Object -ComObject WScript.Shell; "
                f'$s = $ws.CreateShortcut("{desktop}"); '
                f'$s.TargetPath = "{exe_path}"; '
                f'$s.WorkingDirectory = "{exe_path.parent}"; '
                '$s.Save()'
            )
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=False)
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
        self.setFixedSize(680, 420)
        root = resource_root()
        icon_path = root / "assets" / "icon.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))

        self.setStyleSheet(
            """
            QWidget { background: #121722; color: #e8eef8; font-size: 13px; }
            QLineEdit, QComboBox {
                background: #1b2232; color: #f4f7fc; border: 1px solid #2e3b56;
                border-radius: 6px; padding: 6px 8px;
            }
            QPushButton {
                background: #243047; color: #eef4ff; border: 1px solid #354566;
                border-radius: 6px; padding: 7px 16px; font-weight: 500;
            }
            QPushButton:hover { background: #2f3f5e; }
            QProgressBar {
                background: #1b2232; border: 1px solid #2e3b56; border-radius: 6px;
                text-align: center; height: 22px;
            }
            QProgressBar::chunk { background: #2f6fed; border-radius: 5px; }
            """
        )

        outer = QHBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # Left artwork banner
        banner = QLabel()
        banner.setFixedSize(220, 420)
        banner_path = root / "assets" / "installer_banner.png"
        if banner_path.exists():
            banner.setPixmap(QPixmap(str(banner_path)))
        outer.addWidget(banner)

        # Right content area
        right = QWidget()
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(24, 18, 24, 20)

        # Top language bar
        top_bar = QHBoxLayout()
        top_bar.addStretch()
        self.lang_lbl = QLabel()
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Русский", "ru")
        self.lang_combo.addItem("English", "en")
        top_bar.addWidget(self.lang_lbl)
        top_bar.addWidget(self.lang_combo)
        right_layout.addLayout(top_bar)

        self.stack = QStackedWidget()
        right_layout.addWidget(self.stack, 1)

        # Page 0: Config
        p0 = QWidget()
        p0_l = QVBoxLayout(p0)
        p0_l.setContentsMargins(0, 8, 0, 0)
        self.welcome_h = QLabel()
        self.welcome_h.setStyleSheet("font-size: 18px; font-weight: 700; color: #ffffff;")
        self.welcome_p = QLabel()
        self.welcome_p.setWordWrap(True)
        self.welcome_p.setStyleSheet("color: #a9b8d4;")
        p0_l.addWidget(self.welcome_h)
        p0_l.addWidget(self.welcome_p)
        p0_l.addSpacing(12)

        self.dir_label = QLabel()
        p0_l.addWidget(self.dir_label)
        dir_row = QHBoxLayout()
        self.dir_edit = QLineEdit(str(default_install_dir()))
        self.browse_btn = QPushButton()
        dir_row.addWidget(self.dir_edit)
        dir_row.addWidget(self.browse_btn)
        p0_l.addLayout(dir_row)
        p0_l.addSpacing(10)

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
        self.install_btn.setStyleSheet("background: #2f6fed; border-color: #4b84f5; color: #ffffff;")
        p0_btns.addWidget(self.cancel_btn)
        p0_btns.addWidget(self.install_btn)
        p0_l.addLayout(p0_btns)
        self.stack.addWidget(p0)

        # Page 1: Installing
        p1 = QWidget()
        p1_l = QVBoxLayout(p1)
        p1_l.addStretch()
        self.inst_h = QLabel()
        self.inst_h.setStyleSheet("font-size: 17px; font-weight: 700; color: #ffffff;")
        self.inst_p = QLabel()
        self.inst_p.setWordWrap(True)
        self.inst_p.setStyleSheet("color: #a9b8d4;")
        self.prog_bar = QProgressBar()
        self.prog_bar.setRange(0, 100)
        p1_l.addWidget(self.inst_h)
        p1_l.addWidget(self.inst_p)
        p1_l.addSpacing(14)
        p1_l.addWidget(self.prog_bar)
        p1_l.addStretch()
        self.stack.addWidget(p1)

        # Page 2: Done
        p2 = QWidget()
        p2_l = QVBoxLayout(p2)
        p2_l.addStretch()
        self.done_h = QLabel()
        self.done_h.setStyleSheet("font-size: 18px; font-weight: 700; color: #7ee787;")
        self.done_p = QLabel()
        self.done_p.setWordWrap(True)
        self.done_p.setStyleSheet("color: #a9b8d4;")
        p2_l.addWidget(self.done_h)
        p2_l.addWidget(self.done_p)
        p2_l.addStretch()
        p2_btns = QHBoxLayout()
        p2_btns.addStretch()
        self.finish_btn = QPushButton()
        self.finish_btn.setStyleSheet("background: #2f6fed; border-color: #4b84f5; color: #ffffff;")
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

    def _lang(self) -> str:
        return self.lang_combo.currentData() or "ru"

    def _retranslate(self) -> None:
        t = TEXTS[self._lang()]
        self.setWindowTitle(t["title"])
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
        self.inst_p.setText(t["installing_p"])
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
        self._worker.progress.connect(self.prog_bar.setValue)
        self._worker.finished_ok.connect(self._on_done)
        self._worker.failed.connect(self._on_fail)
        self._worker.start()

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
