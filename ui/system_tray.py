
from PyQt5.QtGui import QIcon
from PyQt5.QtWidgets import QAction, QMenu, QSystemTrayIcon


class SystemTray:
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.icon = QIcon("ui/res/plus.png")
        self._tray = QSystemTrayIcon()
        self._tray.setIcon(self.icon)
        self._tray.setToolTip("Syndicate")
        self._tray.activated.connect(self._fire_open)

        menu = QMenu()
        self.open_action = self._add_action(menu, "open")
        self.exit_action = self._add_action(menu, "exit")
        self._tray.setContextMenu(menu)

    @staticmethod
    def _add_action(menu: QMenu, text: str) -> QAction:
        action = menu.addAction(text)
        assert action is not None  # addAction(text) never fails
        return action

    def _fire_open(self, e):
        """On system tray icon double click"""
        if QSystemTrayIcon.ActivationReason.DoubleClick == e:
            self.open_action.activate(QAction.ActionEvent.Trigger)

    def show_message(self, title, message):
        was_visible = self._tray.isVisible
        self._tray.show()
        self._tray.showMessage(title, message, self.icon)
        if was_visible:
            self._tray.hide()

    def show(self):
        self._tray.show()

    def hide(self):
        self._tray.hide()
