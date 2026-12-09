"""Modern dark-themed Settings & Auto-Rules Editor Dialog."""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from src.core.config import ConfigManager
from src.ui.tray_icon import create_app_icon
from src.win32_api.dwm import set_dark_titlebar


DIALOG_QSS = """
QDialog { background-color: #0F172A; color: #F1F5F9; font-family: 'Segoe UI', sans-serif; }
QTabWidget::pane { border: 1px solid #334155; border-radius: 8px; background: #1E293B; padding: 8px; }
QTabBar::tab { background: #1E293B; color: #94A3B8; padding: 8px 16px; border-top-left-radius: 6px; border-top-right-radius: 6px; margin-right: 4px; font-weight: 600; }
QTabBar::tab:selected { background: #0284C7; color: #FFFFFF; }
QLabel { color: #E2E8F0; }
QCheckBox { color: #E2E8F0; spacing: 8px; }
QLineEdit, QSpinBox, QComboBox {
    background-color: #0F172A; color: #F8FAFC; border: 1px solid #475569;
    border-radius: 6px; padding: 5px 8px;
}
QPushButton {
    background-color: #334155; color: #F8FAFC; border: 1px solid #475569;
    border-radius: 6px; padding: 6px 14px; font-weight: 600;
}
QPushButton:hover { background-color: #475569; }
QPushButton#primary { background-color: #0284C7; border-color: #38BDF8; }
QPushButton#primary:hover { background-color: #0369A1; }
QPushButton#danger { background-color: #B91C1C; border-color: #EF4444; }
QTableWidget {
    background-color: #0F172A; color: #F1F5F9; gridline-color: #334155;
    border: 1px solid #334155; border-radius: 6px;
}
QHeaderView::section {
    background-color: #1E293B; color: #CBD5E1; padding: 6px; border: none;
    border-bottom: 1px solid #334155; font-weight: 600;
}
"""


class SettingsDialog(QDialog):
    """Settings window for General preferences, Focus Border, Auto Rules, and Hotkeys."""

    def __init__(
        self,
        config: ConfigManager,
        on_settings_saved: Callable[[], None],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.config = config
        self._on_settings_saved = on_settings_saved
        self._border_color = str(config.get("focus_border_color", "#38BDF8"))

        self.setWindowTitle("WinFlux — Ayarlar & Otomatik Kurallar")
        self.setWindowIcon(create_app_icon())
        self.setMinimumSize(680, 480)
        self.setStyleSheet(DIALOG_QSS)

        self._build_ui()
        self._load_values()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        set_dark_titlebar(int(self.winId()), True)

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 14, 14, 14)
        root.setSpacing(12)

        tabs = QTabWidget()
        tabs.addTab(self._build_general_tab(), "⚙️ Genel & Görünüm")
        tabs.addTab(self._build_rules_tab(), "🤖 Otomatik Kurallar (.exe)")
        tabs.addTab(self._build_hotkeys_tab(), "⌨️ Kısayollar")
        root.addWidget(tabs, 1)

        footer = QHBoxLayout()
        footer.addStretch(1)
        btn_cancel = QPushButton("İptal")
        btn_cancel.clicked.connect(self.reject)
        btn_save = QPushButton("Kaydet ve Uygula")
        btn_save.setObjectName("primary")
        btn_save.clicked.connect(self._save)
        footer.addWidget(btn_cancel)
        footer.addWidget(btn_save)
        root.addLayout(footer)

    def _build_general_tab(self) -> QWidget:
        w = QWidget()
        form = QFormLayout(w)
        form.setSpacing(12)
        form.setContentsMargins(16, 16, 16, 16)

        self._chk_toolbar = QCheckBox("Aktif pencere üst kenarında yüzen kontrol çubuğunu göster")
        form.addRow("Yüzen Araç Çubuğu:", self._chk_toolbar)

        self._chk_pin_badges = QCheckBox("Sabitlenen pencerelerin sağ üstünde kırmızı iğne rozeti göster")
        form.addRow("İğne Rozetleri:", self._chk_pin_badges)

        self._spin_op_step = QSpinBox()
        self._spin_op_step.setRange(5, 25)
        self._spin_op_step.setSuffix(" %")
        form.addRow("Şeffaflık Adımı:", self._spin_op_step)

        self._spin_ghost_op = QSpinBox()
        self._spin_ghost_op.setRange(15, 90)
        self._spin_ghost_op.setSuffix(" %")
        form.addRow("Hayalet Mod Opaklığı:", self._spin_ghost_op)

        self._cmb_dark_style = QComboBox()
        self._cmb_dark_style.addItem("Akıllı Karanlık Mod (Koyu pencereleri ters çevirmez)", "smart")
        self._cmb_dark_style.addItem("Gece Karartma / Dim (Hiçbir rengi ters çevirmez)", "dim")
        self._cmb_dark_style.addItem("Zorla Renk Ters Çevirme (Her pencerede uygula)", "invert")
        form.addRow("Karanlık Mod Filtresi:", self._cmb_dark_style)

        self._chk_border = QCheckBox("Aktif pencere etrafında renkli odak çerçevesi göster")
        form.addRow("Odak Çerçevesi:", self._chk_border)

        border_row = QHBoxLayout()
        self._btn_color = QPushButton("Renk Seç")
        self._btn_color.clicked.connect(self._pick_color)
        self._spin_border_w = QSpinBox()
        self._spin_border_w.setRange(1, 6)
        self._spin_border_w.setSuffix(" px")
        border_row.addWidget(self._btn_color)
        border_row.addWidget(QLabel("Kalınlık:"))
        border_row.addWidget(self._spin_border_w)
        border_row.addStretch(1)
        form.addRow("Çerçeve Stili:", border_row)

        return w

    def _build_rules_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        hint = QLabel(
            "Belirlediğiniz .exe uygulamaları açıldığında otomatik olarak Always on Top, "
            "şeffaflık, hayalet mod veya karanlık mod uygulanır."
        )
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #94A3B8; font-size: 12px;")
        layout.addWidget(hint)

        self._rules_table = QTableWidget(0, 6)
        self._rules_table.setHorizontalHeaderLabels(
            ["Aktif", "Uygulama (.exe)", "Üstte Tut", "Opaklık %", "Hayalet", "Karanlık"]
        )
        header = self._rules_table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        for col in (0, 2, 3, 4, 5):
            header.setSectionResizeMode(col, QHeaderView.ResizeMode.ResizeToContents)
        layout.addWidget(self._rules_table, 1)

        # Quick add bar
        add_bar = QHBoxLayout()
        self._txt_exe = QLineEdit()
        self._txt_exe.setPlaceholderText("Örn: vlc.exe, notepad.exe, calculatorapp.exe")
        btn_add = QPushButton("+ Kural Ekle")
        btn_add.setObjectName("primary")
        btn_add.clicked.connect(self._add_rule_row)
        btn_del = QPushButton("Seçiliyi Sil")
        btn_del.setObjectName("danger")
        btn_del.clicked.connect(self._delete_selected_rule)
        add_bar.addWidget(self._txt_exe, 1)
        add_bar.addWidget(btn_add)
        add_bar.addWidget(btn_del)
        layout.addLayout(add_bar)

        return w

    def _build_hotkeys_tab(self) -> QWidget:
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setContentsMargins(10, 10, 10, 10)

        table = QTableWidget(0, 2)
        table.setHorizontalHeaderLabels(["Kısayol", "İşlev"])
        table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)

        shortcuts = [
            ("Ctrl + Alt + T", "Aktif pencereyi Her Zaman Üstte sabitle / kaldır"),
            ("Ctrl + Alt + Yukarı Ok", "Aktif pencere opaklığını artır (+%10)"),
            ("Ctrl + Alt + Aşağı Ok", "Aktif pencere opaklığını azalt (-%10)"),
            ("Ctrl + Alt + G", "Tıklama Geçirgenliği (Hayalet Mod) aç / kapat"),
            ("Ctrl + Alt + P", "Canlı PiP Küçültme (DWM Thumbnail Shrink)"),
            ("Ctrl + Alt + D", "Karanlık Mod Zorla (Smart Dark Mode)"),
            ("Ctrl + Alt + Space", "Yüzen kontrol çubuğunu göster / gizle"),
            ("Ctrl + Alt + Sol / Sağ Ok", "Pencereyi sol / sağ yarıya yasla"),
            ("Ctrl + Alt + Numpad 7 / 9 / 1 / 3", "Pencereyi 4 köşeye yerleştir"),
            ("Ctrl + Alt + Numpad 4 / 5 / 6", "3'lü dikey sütun yerleşimi (1/3 - 2/3 - 3/3)"),
            ("Ctrl + Alt + C", "Pencereyi ekranın tam ortasına yerleştir"),
        ]
        table.setRowCount(len(shortcuts))
        for r, (hk, desc) in enumerate(shortcuts):
            item_hk = QTableWidgetItem(hk)
            item_hk.setForeground(QColor("#38BDF8"))
            table.setItem(r, 0, item_hk)
            table.setItem(r, 1, QTableWidgetItem(desc))

        layout.addWidget(table)
        return w

    def _load_values(self) -> None:
        self._chk_toolbar.setChecked(bool(self.config.get("floating_toolbar_enabled", True)))
        self._chk_pin_badges.setChecked(bool(self.config.get("show_pin_badges", True)))
        self._spin_op_step.setValue(int(self.config.get("opacity_step", 10)))
        self._spin_ghost_op.setValue(int(self.config.get("ghost_opacity", 55)))

        style = str(self.config.get("dark_mode_style", "smart"))
        idx = self._cmb_dark_style.findData(style)
        self._cmb_dark_style.setCurrentIndex(max(0, idx))

        self._chk_border.setChecked(bool(self.config.get("focus_border_enabled", False)))
        self._spin_border_w.setValue(int(self.config.get("focus_border_width", 2)))
        self._update_color_button()

        self._rules_table.setRowCount(0)
        for rule in self.config.auto_rules:
            self._insert_rule_row(rule)

    def _update_color_button(self) -> None:
        self._btn_color.setStyleSheet(
            f"background-color: {self._border_color}; color: #0F172A; font-weight: 700;"
        )
        self._btn_color.setText(self._border_color.upper())

    def _pick_color(self) -> None:
        chosen = QColorDialog.getColor(QColor(self._border_color), self, "Odak Çerçevesi Rengi")
        if chosen.isValid():
            self._border_color = chosen.name()
            self._update_color_button()

    def _insert_rule_row(self, rule: dict) -> None:
        row = self._rules_table.rowCount()
        self._rules_table.insertRow(row)

        def _make_check(checked: bool) -> QWidget:
            box = QWidget()
            lay = QHBoxLayout(box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
            cb = QCheckBox()
            cb.setChecked(bool(checked))
            lay.addWidget(cb)
            return box

        self._rules_table.setCellWidget(row, 0, _make_check(rule.get("enabled", True)))
        self._rules_table.setItem(row, 1, QTableWidgetItem(str(rule.get("exe", ""))))
        self._rules_table.setCellWidget(row, 2, _make_check(rule.get("always_on_top", True)))

        spin = QSpinBox()
        spin.setRange(15, 100)
        spin.setValue(int(rule.get("opacity", 100)))
        self._rules_table.setCellWidget(row, 3, spin)

        self._rules_table.setCellWidget(row, 4, _make_check(rule.get("click_through", False)))
        self._rules_table.setCellWidget(row, 5, _make_check(rule.get("dark_mode", False)))

    def _add_rule_row(self) -> None:
        exe = self._txt_exe.text().strip().lower()
        if not exe:
            return
        if not exe.endswith(".exe"):
            exe += ".exe"
        self._insert_rule_row(
            {
                "exe": exe,
                "enabled": True,
                "always_on_top": True,
                "opacity": 90,
                "click_through": False,
                "dark_mode": False,
            }
        )
        self._txt_exe.clear()

    def _delete_selected_rule(self) -> None:
        row = self._rules_table.currentRow()
        if row >= 0:
            self._rules_table.removeRow(row)

    def _collect_rules(self) -> list[dict]:
        rules = []
        for row in range(self._rules_table.rowCount()):
            exe_item = self._rules_table.item(row, 1)
            exe = exe_item.text().strip().lower() if exe_item else ""
            if not exe:
                continue

            def _is_checked(col: int) -> bool:
                cell = self._rules_table.cellWidget(row, col)
                cb = cell.findChild(QCheckBox) if cell else None
                return bool(cb and cb.isChecked())

            spin = self._rules_table.cellWidget(row, 3)
            opacity = spin.value() if isinstance(spin, QSpinBox) else 100

            rules.append(
                {
                    "enabled": _is_checked(0),
                    "exe": exe,
                    "always_on_top": _is_checked(2),
                    "opacity": opacity,
                    "click_through": _is_checked(4),
                    "dark_mode": _is_checked(5),
                }
            )
        return rules

    def _save(self) -> None:
        self.config.set("floating_toolbar_enabled", self._chk_toolbar.isChecked(), autosave=False)
        self.config.set("show_pin_badges", self._chk_pin_badges.isChecked(), autosave=False)
        self.config.set("opacity_step", self._spin_op_step.value(), autosave=False)
        self.config.set("ghost_opacity", self._spin_ghost_op.value(), autosave=False)
        self.config.set("dark_mode_style", self._cmb_dark_style.currentData(), autosave=False)
        self.config.set("focus_border_enabled", self._chk_border.isChecked(), autosave=False)
        self.config.set("focus_border_color", self._border_color, autosave=False)
        self.config.set("focus_border_width", self._spin_border_w.value(), autosave=False)
        self.config.set_auto_rules(self._collect_rules())

        self._on_settings_saved()
        self.accept()
