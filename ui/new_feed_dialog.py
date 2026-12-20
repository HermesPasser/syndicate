import xml.etree.ElementTree as ET

from PyQt5 import QtCore, QtWidgets, uic

from aggregator.fetch import fetch_rss
from aggregator.service import FeedService, SubscriptionExistsError

class NewFeedDialog(QtWidgets.QDialog):
    def __init__(self, feed: FeedService, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._initialize_component()
        self.xml_text = ""
        self.feed = feed

    def _initialize_component(self):
        uic.loadUi("ui/new_feed_dialog.ui", self)
        self.setWindowFlag(QtCore.Qt.WindowType.WindowContextHelpButtonHint, False)
        self.setFixedSize(self.width(), self.height())
        self.button_load.clicked.connect(lambda: self._load_clicked())
        self.accepted.connect(lambda: self._ok_clicked())

    def show(self):
        self.edit_title.setEnabled(False)
        self.label_message.setText("")
        self.edit_title.setText("")
        self.edit_url.setText("")
        self.xml_text = ""
        super().show()

    def _ok_clicked(self):
        if self.xml_text != "":
            url = self.edit_url.text()
            title = self.edit_title.text().strip()
            # FIXME: this is threadblocking and the
            # files are huge
            # FIXME: add an option to not be notified if a new item added
            # since this will add a lot of items
            try:
                self.feed.add_subscription(
                    url, title or None, xml=self.xml_text, notify=True
                )
            except SubscriptionExistsError:
                pass

    def _load_clicked(self):
        url = self.edit_url.text()
        try:
            self.xml_text = fetch_rss(url)
            root = ET.fromstring(self.xml_text)
        except Exception as e:
            # TODO: make proper error handling for better messages
            self.label_message.setText(str(e))
        else:
            self.label_message.setText("")
            self.edit_title.setEnabled(True)
            self.edit_title.setText(root.find("channel").find("title").text)
