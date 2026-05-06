from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import QHBoxLayout, QMainWindow, QStackedWidget, QWidget

from app import APP_NAME
from app.stores.account_store import AccountStore
from app.stores.coordinate_store import CoordinateStore
from app.stores.log_store import LogStore
from app.stores.result_store import ResultStore
from app.stores.settings_store import SettingsStore
from .account_manager_page import AccountManagerPage
from .coordinate_manager_page import CoordinateManagerPage
from .execute_page import ExecutePage
from .logs_page import LogsPage
from .results_page import ResultsPage
from .settings_page import SettingsPage
from .sidebar import Sidebar
from .theme import build_stylesheet, current_profile


def load_cjk_fonts() -> None:
    font_candidates = (
        Path(r"C:\Windows\Fonts\NotoSansTC-VF.ttf"),
        Path(r"C:\Windows\Fonts\msjh.ttc"),
    )
    loaded_family = ""
    for font_path in font_candidates:
        if not font_path.exists():
            continue
        font_id = QFontDatabase.addApplicationFont(str(font_path))
        families = QFontDatabase.applicationFontFamilies(font_id)
        if families and not loaded_family:
            loaded_family = families[0]
    if loaded_family:
        from PySide6.QtWidgets import QApplication

        instance = QApplication.instance()
        if instance is not None:
            instance.setFont(QFont(loaded_family, 10))


class MainWindow(QMainWindow):
    def __init__(self, base_dir: Path | None = None) -> None:
        super().__init__()
        load_cjk_fonts()
        self.base_dir = Path(base_dir) if base_dir is not None else Path(__file__).resolve().parents[1]
        self.setWindowTitle(APP_NAME)
        self.resize(1180, 760)
        self.setMinimumSize(500, 620)

        self.account_store = AccountStore(self.base_dir)
        self.coordinate_store = CoordinateStore(self.base_dir)
        self.settings_store = SettingsStore(self.base_dir)
        self.result_store = ResultStore(self.base_dir)
        self.log_store = LogStore(self.base_dir)

        root = QWidget()
        root.setObjectName("appRoot")
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.sidebar = Sidebar()
        self.stack = QStackedWidget()
        root_layout.addWidget(self.sidebar)
        root_layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.execute_page = ExecutePage(self.account_store, self.coordinate_store, self.result_store, self.log_store)
        self.coordinate_page = CoordinateManagerPage(self.account_store, self.coordinate_store)
        self.account_page = AccountManagerPage(self.account_store)
        self.results_page = ResultsPage(self.result_store)
        self.logs_page = LogsPage(self.log_store)
        self.settings_page = SettingsPage(self.settings_store)

        self.pages = {
            "execute": self.execute_page,
            "coordinates": self.coordinate_page,
            "accounts": self.account_page,
            "results": self.results_page,
            "logs": self.logs_page,
            "settings": self.settings_page,
        }
        for page in self.pages.values():
            self.stack.addWidget(page)

        self.sidebar.page_requested.connect(self.show_page)
        self.execute_page.open_coordinates_requested.connect(lambda: self.show_page("coordinates"))
        self.execute_page.activity_changed.connect(self.refresh_activity_pages)
        self.account_page.accounts_changed.connect(self.on_accounts_changed)
        self.coordinate_page.coordinates_changed.connect(self.on_coordinates_changed)

        self.setStyleSheet(build_stylesheet())
        self.show_page("execute")

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        if event.size().width() < 700:
            self.sidebar.setFixedWidth(164)
        else:
            self.sidebar.setFixedWidth(int(current_profile()["nav_width"]))

    def show_page(self, key: str) -> None:
        if key not in self.pages:
            key = "execute"
        self.stack.setCurrentWidget(self.pages[key])
        if key in {"execute", "accounts", "results", "logs", "settings"}:
            self.sidebar.set_current(key)
        elif key == "coordinates":
            self.sidebar.set_current("execute")

    def on_accounts_changed(self) -> None:
        self.coordinate_page.refresh_accounts()
        self.execute_page.refresh_data()

    def on_coordinates_changed(self) -> None:
        self.execute_page.refresh_data()

    def refresh_activity_pages(self) -> None:
        self.results_page.refresh()
        self.logs_page.refresh()
