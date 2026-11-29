from __future__ import annotations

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
        self.on_apply = on_apply
        self.setWindowTitle("Seasons Desktop — Настройки")
        self.setMinimumWidth(470)
        icon_path = Path(__file__).resolve().parent.parent.parent / "assets" / "icon.png"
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

        # Status banner
        self.status_label = QLabel(self._format_status(snapshot))
        self.status_label.setWordWrap(True)
        self.status_label.setStyleSheet(
            "background: #1e2430; color: #e8eef8; padding: 10px; border-radius: 6px;"
        )
        layout.addWidget(self.status_label)

        form = QFormLayout()

        # City search row (Russian & English supported)
        city_row = QHBoxLayout()
        self.city_edit = QLineEdit(cfg.city)
        self.city_edit.setPlaceholderText("Введите город (например: Москва, Казань, Минск)")
        self.search_btn = QPushButton("Найти")
        self.auto_loc_btn = QPushButton("По IP")
        city_row.addWidget(self.city_edit)
        city_row.addWidget(self.search_btn)
        city_row.addWidget(self.auto_loc_btn)
        form.addRow("Город:", city_row)

        self.city_results = QListWidget()
        self.city_results.setMaximumHeight(95)
        self.city_results.hide()
        layout.addLayout(form)
        layout.addWidget(self.city_results)

        form2 = QFormLayout()
        self.coords_label = QLabel(f"{cfg.latitude:.4f}, {cfg.longitude:.4f}")
        form2.addRow("Координаты:", self.coords_label)

        self.provider_combo = QComboBox()
        self.provider_combo.addItem("Open-Meteo (зарубежный, без ключа)", "open-meteo")
        self.provider_combo.addItem("wttr.in (зарубежный, без ключа)", "wttr")
        self.provider_combo.addItem("Яндекс Погода (нужен API-ключ)", "yandex")
        self.provider_combo.addItem("Gismeteo (нужен API-токен)", "gismeteo")
        self.provider_combo.addItem("OpenWeatherMap (зарубежный, нужен API-ключ)", "openweather")
        idx = self.provider_combo.findData(cfg.weather_provider)
        if idx >= 0:
            self.provider_combo.setCurrentIndex(idx)
        form2.addRow("Сервис погоды:", self.provider_combo)

        self.api_key_edit = QLineEdit(cfg.weather_api_key)
        self.api_key_edit.setPlaceholderText("Вставьте API-ключ (для Яндекс / Gismeteo / OWM)")
        self.api_key_edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.api_key_label = QLabel("API-ключ:")
        form2.addRow(self.api_key_label, self.api_key_edit)

        self.api_hint_label = QLabel()
        self.api_hint_label.setWordWrap(True)
        self.api_hint_label.setOpenExternalLinks(True)
        self.api_hint_label.setStyleSheet("color: #93a7c8; font-size: 11px;")
        form2.addRow("", self.api_hint_label)

        self.provider_combo.currentIndexChanged.connect(self._toggle_api_key_row)
        self._toggle_api_key_row()

        self.sync_spin = QSpinBox()
        self.sync_spin.setRange(5, 60)
        self.sync_spin.setSuffix(" мин")
        self.sync_spin.setValue(cfg.sync_interval_minutes)
        form2.addRow("Обновление погоды и солнца:", self.sync_spin)

        self.season_combo = QComboBox()
        self.season_combo.addItem("Авто (по погоде и календарю)", "auto")
        self.season_combo.addItem("Зима (снег + снегоуборщик)", "winter")
        self.season_combo.addItem("Весна (снег тает + лепестки)", "spring")
        self.season_combo.addItem("Лето (солнце + светлячки)", "summer")
        self.season_combo.addItem("Осень (листопад)", "autumn")
        s_idx = self.season_combo.findData(cfg.season_mode)
        if s_idx >= 0:
            self.season_combo.setCurrentIndex(s_idx)
        form2.addRow("Режим сезона:", self.season_combo)

        self.intensity_spin = QDoubleSpinBox()
        self.intensity_spin.setRange(0.3, 2.0)
        self.intensity_spin.setSingleStep(0.1)
        self.intensity_spin.setValue(cfg.intensity_scale)
        form2.addRow("Интенсивность эффектов:", self.intensity_spin)

        layout.addLayout(form2)

        self.chk_plow = QCheckBox("Жёлтая снегоуборочная машина на панели задач")
        self.chk_plow.setChecked(cfg.show_snowplow)
        layout.addWidget(self.chk_plow)

        self.chk_icon_snow = QCheckBox("Снег слегка заметает левые иконки")
        self.chk_icon_snow.setChecked(cfg.enable_icon_snow)
        layout.addWidget(self.chk_icon_snow)

        self.chk_autostart = QCheckBox("Запускать автоматически при входе в систему")
        self.chk_autostart.setChecked(cfg.autostart)
        layout.addWidget(self.chk_autostart)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.save_btn = QPushButton("Применить")
        self.save_btn.setStyleSheet("background: #2f6fed; border-color: #4b84f5; color: #ffffff;")
        self.cancel_btn = QPushButton("Свернуть в трей")
        btn_row.addWidget(self.cancel_btn)
        btn_row.addWidget(self.save_btn)
        layout.addLayout(btn_row)

        self._selected_lat = cfg.latitude
        self._selected_lon = cfg.longitude
        self._city_dirty = False

        self.city_edit.textEdited.connect(self._mark_city_dirty)
        self.search_btn.clicked.connect(self._on_search)
        self.auto_loc_btn.clicked.connect(self._on_auto_ip)
        self.city_results.itemClicked.connect(self._on_city_picked)
        self.save_btn.clicked.connect(self._on_save)
        self.cancel_btn.clicked.connect(self.hide)

    @staticmethod
    def _format_status(snap: Optional[WeatherSnapshot]) -> str:
        if not snap:
            return "Погода ещё загружается..."
        seasons_ru = {
            "winter": "Зима",
            "spring": "Весна",
            "summer": "Лето",
            "autumn": "Осень",
        }
        return (
            f"Сезон: {seasons_ru.get(snap.season, snap.season)} | "
            f"Темп: {snap.temperature_c:+.1f}°C | "
            f"Ветер: {snap.wind_speed_kmh:.0f} км/ч\n"
            f"Восход: {snap.sunrise.strftime('%H:%M')} | "
            f"Закат: {snap.sunset.strftime('%H:%M')} | "
            f"Источник: {snap.source}"
        )

    def _on_search(self) -> None:
        query = self.city_edit.text().strip()
        if not query:
            return
        try:
            results = search_cities(query)
        except Exception as exc:
            QMessageBox.warning(self, "Ошибка поиска", f"Не удалось найти город: {exc}")
            return

        self.city_results.clear()
        if not results:
            self.city_results.hide()
            QMessageBox.information(self, "Поиск города", "Ничего не найдено.")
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

    def _mark_city_dirty(self) -> None:
        self._city_dirty = True

    def update_status(self, snap: Optional[WeatherSnapshot]) -> None:
        self.status_label.setText(self._format_status(snap))

    def _on_city_picked(self, item: QListWidgetItem) -> None:
        name, lat, lon = item.data(Qt.ItemDataRole.UserRole)
        self.city_edit.setText(name)
        self._selected_lat = float(lat)
        self._selected_lon = float(lon)
        self._city_dirty = False
        self.coords_label.setText(f"{self._selected_lat:.4f}, {self._selected_lon:.4f}")
        self.city_results.hide()

    def _on_auto_ip(self) -> None:
        loc = detect_location_by_ip()
        if not loc:
            QMessageBox.warning(self, "Геолокация", "Не удалось определить регион по IP.")
            return
        self.city_edit.setText(loc["city"])
        self._selected_lat = loc["latitude"]
        self._selected_lon = loc["longitude"]
        self._city_dirty = False
        self.coords_label.setText(f"{self._selected_lat:.4f}, {self._selected_lon:.4f}")

    def _toggle_api_key_row(self) -> None:
        provider = self.provider_combo.currentData()
        needs_key = provider in ("yandex", "gismeteo", "openweather")
        self.api_key_label.setVisible(needs_key)
        self.api_key_edit.setVisible(needs_key)
        self.api_hint_label.setVisible(needs_key)
        hints = {
            "yandex": (
                'Ключ Яндекс Погоды: зарегистрируйтесь в '
                '<a href="https://developer.tech.yandex.ru/" style="color:#6ea8fe;">Кабинете разработчика Яндекса</a>, '
                'подключите «API Яндекс.Погоды» и скопируйте ключ (X-Yandex-Weather-Key).'
            ),
            "gismeteo": (
                'Токен Gismeteo: выдаётся по запросу на '
                '<a href="mailto:b2b@gismeteo.ru" style="color:#6ea8fe;">b2b@gismeteo.ru</a> '
                '(<a href="https://docs.gismeteo.net/v4/weather/" style="color:#6ea8fe;">документация API v4</a>, '
                'заголовок X-Gismeteo-Token).'
            ),
            "openweather": (
                'Ключ OpenWeatherMap: создайте бесплатный аккаунт на '
                '<a href="https://home.openweathermap.org/api_keys" style="color:#6ea8fe;">openweathermap.org/api_keys</a> '
                'и скопируйте ключ.'
            ),
        }
        self.api_hint_label.setText(hints.get(provider, ""))

    def _on_save(self) -> None:
        city_text = self.city_edit.text().strip()
        if city_text and self._city_dirty:
            try:
                results = search_cities(city_text)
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
        self.cfg.weather_provider = self.provider_combo.currentData()
        self.cfg.weather_api_key = self.api_key_edit.text().strip()
        self.cfg.sync_interval_minutes = self.sync_spin.value()
        self.cfg.season_mode = self.season_combo.currentData()
        self.cfg.intensity_scale = self.intensity_spin.value()
        self.cfg.show_plow = self.chk_plow.isChecked()
        self.cfg.enable_icon_snow = self.chk_icon_snow.isChecked()
        self.cfg.autostart = self.chk_autostart.isChecked()
        self.cfg.configured = True
        self.on_apply(self.cfg)
