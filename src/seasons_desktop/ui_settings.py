from __future__ import annotations

import sys
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from .config import AppConfig
from .i18n import tr
from .weather import WeatherSnapshot, detect_location_by_ip, search_cities


class SettingsDialog(QDialog):
    def __init__(
        self,
        cfg: AppConfig,
        snapshot: Optional[WeatherSnapshot],
        on_apply: Callable[[AppConfig], None],
        parent=None,
    ):
        super().__init__(parent)
        self.cfg = cfg
        self.snapshot = snapshot
        self.on_apply = on_apply
        self.setMinimumWidth(470)
        base = Path(sys._MEIPASS) if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS") else Path(__file__).resolve().parent.parent.parent
        icon_path = base / "assets" / "icon.png"
        if icon_path.exists():
            self.setWindowIcon(QIcon(str(icon_path)))
        self.setStyleSheet(
            """
            QDialog { background: #131822; color: #e8eef8; font-size: 13px; }
            QLabel { color: #d6e0f0; }
            QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QListWidget {
                background: #1c2333; color: #f1f5f9; border: 1px solid #2e3952;
                border-radius: 6px; padding: 5px 8px;
            }
            QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
                border: 1px solid #5b9bff;
            }
            QPushButton {
                background: #253047; color: #eef4ff; border: 1px solid #354463;
                border-radius: 6px; padding: 6px 14px; font-weight: 500;
            }
            QPushButton:hover { background: #2f3e5c; }
            QCheckBox { color: #dbe6f6; spacing: 8px; }
            """
        )

        layout = QVBoxLayout(self)

        self.status_label = QLabel()
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "background: #1e2430; color: #e8eef8; padding: 10px; border-radius: 6px;"
        )
        layout.addWidget(self.status_label)

        form = QFormLayout()
        city_row = QHBoxLayout()
        self.city_edit = QLineEdit(cfg.city)
        self.search_btn = QPushButton()
        self.auto_loc_btn = QPushButton()
        city_row.addWidget(self.city_edit)
        city_row.addWidget(self.search_btn)
        city_row.addWidget(self.auto_loc_btn)
        self.city_row_label = QLabel()
        form.addRow(self.city_row_label, city_row)

        self.city_results = QListWidget()
        self.city_results.setMaximumHeight(95)
        self.city_results.hide()
        layout.addLayout(form)
        layout.addWidget(self.city_results)

        form2 = QFormLayout()
        self.coords_row_label = QLabel()
        self.coords_label = QLabel(f"{cfg.latitude:.4f}, {cfg.longitude:.4f}")
        form2.addRow(self.coords_row_label, self.coords_label)

        self.lang_row_label = QLabel()
        self.lang_combo = QComboBox()
        self.lang_combo.addItem("Русский", "ru")
        self.lang_combo.addItem("English", "en")
        l_idx = self.lang_combo.findData(cfg.language)
        if l_idx >= 0:
            self.lang_combo.setCurrentIndex(l_idx)
        form2.addRow(self.lang_row_label, self.lang_combo)

        self.sync_row_label = QLabel()
        self.sync_spin = QSpinBox()
        self.sync_spin.setRange(5, 60)
        self.sync_spin.setValue(cfg.sync_interval_minutes)
        form2.addRow(self.sync_row_label, self.sync_spin)

        self.season_row_label = QLabel()
        self.season_combo = QComboBox()
        for key in ("auto", "winter", "spring", "summer", "autumn"):
            self.season_combo.addItem("", key)
        s_idx = self.season_combo.findData(cfg.season_mode)
        if s_idx >= 0:
            self.season_combo.setCurrentIndex(s_idx)
        form2.addRow(self.season_row_label, self.season_combo)

        self.intensity_row_label = QLabel()
        self.intensity_spin = QDoubleSpinBox()
        self.intensity_spin.setRange(0.3, 2.0)
        self.intensity_spin.setSingleStep(0.1)
        self.intensity_spin.setValue(cfg.intensity_scale)
        form2.addRow(self.intensity_row_label, self.intensity_spin)

        layout.addLayout(form2)

        self.chk_plow = QCheckBox()
        self.chk_plow.setChecked(cfg.show_snowplow)
        layout.addWidget(self.chk_plow)

        self.chk_autostart = QCheckBox()
        self.chk_autostart.setChecked(cfg.autostart)
        layout.addWidget(self.chk_autostart)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.save_btn = QPushButton()
        self.save_btn.setStyleSheet("background: #2f6fed; border-color: #4b84f5; color: #ffffff;")
        self.cancel_btn = QPushButton()
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

        self._selected_lat = cfg.latitude
        self._selected_lon = cfg.longitude
        self._city_dirty = False

        self.lang_combo.currentIndexChanged.connect(self._retranslate)
        self.city_edit.textEdited.connect(self._mark_city_dirty)
        self.search_btn.clicked.connect(self._on_search)
        self.auto_loc_btn.clicked.connect(self._on_auto_ip)
        self.city_results.itemClicked.connect(self._on_city_picked)
        self.save_btn.clicked.connect(self._on_save)
        self.cancel_btn.clicked.connect(self.hide)

        self._retranslate()

    def _lang(self) -> str:
        return self.lang_combo.currentData() or "ru"

    def _retranslate(self) -> None:
        lang = self._lang()
        self.setWindowTitle(tr(lang, "window_title"))
        self.city_row_label.setText(tr(lang, "city_label"))
        self.city_edit.setPlaceholderText(tr(lang, "city_placeholder"))
        self.search_btn.setText(tr(lang, "btn_find"))
        self.auto_loc_btn.setText(tr(lang, "btn_ip"))
        self.coords_row_label.setText(tr(lang, "coords_label"))
        self.lang_row_label.setText(tr(lang, "lang_label"))
        self.sync_row_label.setText(tr(lang, "sync_label"))
        self.sync_spin.setSuffix(tr(lang, "sync_suffix"))
        self.season_row_label.setText(tr(lang, "season_label"))
        self.intensity_row_label.setText(tr(lang, "intensity_label"))
        self.chk_plow.setText(tr(lang, "chk_plow"))
        self.chk_autostart.setText(tr(lang, "chk_autostart"))
        self.save_btn.setText(tr(lang, "btn_apply"))
        self.cancel_btn.setText(tr(lang, "btn_tray"))

        keys = ("season_auto", "season_winter", "season_spring", "season_summer", "season_autumn")
        for i, key in enumerate(keys):
            self.season_combo.setItemText(i, tr(lang, key))

        self.update_status(self.snapshot)

    def _format_status(self, snap: Optional[WeatherSnapshot]) -> str:
        lang = self._lang()
        if not snap:
            return tr(lang, "loading")
        s_name = tr(lang, f"name_{snap.season}")
        return tr(
            lang,
            "status_fmt",
            season=s_name,
            temp=snap.temperature_c,
            wind=snap.wind_speed_kmh,
            source=snap.source,
        )

    def _mark_city_dirty(self) -> None:
        self._city_dirty = True

    def update_status(self, snap: Optional[WeatherSnapshot]) -> None:
        self.snapshot = snap
        self.status_label.setText(self._format_status(snap))

    def _on_search(self) -> None:
        lang = self._lang()
        query = self.city_edit.text().strip()
        if not query:
            return
        try:
            results = search_cities(query, language=lang)
        except Exception as exc:
            QMessageBox.warning(self, tr(lang, "err_search_title"), tr(lang, "err_search_msg", err=exc))
            return

        self.city_results.clear()
        if not results:
            self.city_results.hide()
            QMessageBox.information(self, tr(lang, "info_search_title"), tr(lang, "info_search_empty"))
            return

        for r in results:
            name = r.get("name", "")
            country = r.get("country", "")
            admin = r.get("admin1", "")
            label = ", ".join(part for part in (name, admin, country) if part)
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, (name, r["latitude"], r["longitude"]))
            self.city_results.addItem(item)
        self.city_results.show()

    def _on_city_picked(self, item: QListWidgetItem) -> None:
        name, lat, lon = item.data(Qt.ItemDataRole.UserRole)
        self.city_edit.setText(name)
        self._selected_lat = float(lat)
        self._selected_lon = float(lon)
        self._city_dirty = False
        self.coords_label.setText(f"{self._selected_lat:.4f}, {self._selected_lon:.4f}")
        self.city_results.hide()

    def _on_auto_ip(self) -> None:
        lang = self._lang()
        loc = detect_location_by_ip()
        if not loc:
            QMessageBox.warning(self, tr(lang, "err_geo_title"), tr(lang, "err_geo_msg"))
            return
        self.city_edit.setText(loc["city"])
        self._selected_lat = loc["latitude"]
        self._selected_lon = loc["longitude"]
        self._city_dirty = False
        self.coords_label.setText(f"{self._selected_lat:.4f}, {self._selected_lon:.4f}")

    def _on_save(self) -> None:
        lang = self._lang()
        city_text = self.city_edit.text().strip()
        if city_text and self._city_dirty:
            try:
                results = search_cities(city_text, language=lang)
                if results:
                    top = results[0]
                    city_text = top.get("name", city_text)
                    self._selected_lat = float(top["latitude"])
                    self._selected_lon = float(top["longitude"])
                    self.city_edit.setText(city_text)
                    self.coords_label.setText(f"{self._selected_lat:.4f}, {self._selected_lon:.4f}")
                    self._city_dirty = False
            except Exception:
                pass

        self.cfg.city = city_text or self.cfg.city
        self.cfg.latitude = self._selected_lat
        self.cfg.longitude = self._selected_lon
        self.cfg.language = lang
        self.cfg.sync_interval_minutes = self.sync_spin.value()
        self.cfg.season_mode = self.season_combo.currentData()
        self.cfg.intensity_scale = self.intensity_spin.value()
        self.cfg.show_snowplow = self.chk_plow.isChecked()
        self.cfg.autostart = self.chk_autostart.isChecked()
        self.cfg.configured = True
        self.on_apply(self.cfg)
