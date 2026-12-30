"""The ClipJar window."""

import sys
import threading
from pathlib import Path

from PySide6.QtCore import QPointF, QSettings, QStandardPaths, Qt, QThread, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QGuiApplication, QIcon, QPainter, QPen
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QComboBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)
from yt_dlp.utils import DownloadCancelled

from clipjar import engine

QUALITIES = {
    "mp4": [
        ("1080p (recommended)", 1080),
        ("720p (smaller file)", 720),
        ("480p (smallest file)", 480),
        ("Highest available (may not play on older devices)", None),
    ],
    "mp3": [
        ("192 kbps (recommended)", 192),
        ("128 kbps (smaller file)", 128),
        ("320 kbps (largest file)", 320),
    ],
}

STYLE = """
QWidget { background: #fbf7f0; color: #2b2320; font-size: 15px; }
QLabel#title { font-size: 30px; font-weight: 700; }
QLabel#subtitle, QLabel#folder { color: #6d5f57; }
QLabel#heading { font-weight: 600; }
QLabel#status[error="true"] { color: #a3261b; }
QLineEdit, QComboBox { background: #ffffff; border: 1px solid #b9aa9d; border-radius: 8px;
    padding: 10px 12px; selection-background-color: #c8401f; selection-color: #ffffff; }
QLineEdit:focus, QComboBox:focus { border: 2px solid #c8401f; padding: 9px 11px; }
QComboBox::drop-down { border: none; width: 32px; }
QComboBox QAbstractItemView { background: #ffffff; selection-background-color: #f6dfd3;
    selection-color: #2b2320; }
QPushButton { background: #efe6da; border: 2px solid transparent; border-radius: 8px;
    padding: 9px 16px; }
QPushButton:hover { background: #e5d8c8; }
QPushButton:focus { border-color: #2b2320; }
QPushButton#kind { background: #ffffff; border: 2px solid #d8cabc; padding: 16px;
    font-weight: 600; }
QPushButton#kind:checked { background: #fbe6dc; border-color: #c8401f; }
QPushButton#kind:focus { border-color: #2b2320; }
QPushButton#primary { background: #c8401f; color: #ffffff; font-size: 17px; font-weight: 600;
    padding: 13px; }
QPushButton#primary:hover { background: #ad3518; }
QPushButton#primary:focus { border-color: #2b2320; }
QPushButton:disabled, QPushButton#primary:disabled, QLineEdit:disabled, QComboBox:disabled {
    color: #75685f; background: #eee7dd; }
QProgressBar { background: #e9ded0; border: none; border-radius: 5px; max-height: 10px; }
QProgressBar::chunk { background: #c8401f; border-radius: 5px; }
"""


class DropDown(QComboBox):
    """Qt hides the native arrow once a combo box is styled, so draw one."""

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor("#6d5f57"), 2))
        x, y = self.width() - 20, self.height() / 2
        painter.drawPolyline([QPointF(x - 5, y - 2), QPointF(x, y + 3), QPointF(x + 5, y - 2)])
        painter.end()


class DownloadThread(QThread):
    title_found = Signal(str)
    progressed = Signal(float)
    converting = Signal()
    saved = Signal(str)
    failed = Signal(str, str)
    cancelled = Signal()

    def __init__(self, request: engine.Request, parent=None):
        super().__init__(parent)
        self.request = request
        self.cancel_requested = threading.Event()

    def run(self):
        try:
            path = engine.download(
                self.request,
                on_title=self.title_found.emit,
                on_progress=self.progressed.emit,
                on_converting=self.converting.emit,
                is_cancelled=self.cancel_requested.is_set,
            )
        except DownloadCancelled:
            self.cancelled.emit()
        except engine.DownloadFailed as error:
            self.failed.emit(str(error), error.detail)
        except Exception as error:  # an escaped exception would leave the window stuck on "Cancel"
            self.failed.emit(engine.FALLBACK_ERROR, repr(error))
        else:
            self.saved.emit(str(path))


class MainWindow(QWidget):
    def __init__(self, settings: QSettings):
        super().__init__()
        self.settings = settings
        self.thread: DownloadThread | None = None
        self.error_detail = ""
        downloads = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        self.folder = Path(settings.value("folder", downloads))

        self.setWindowTitle("ClipJar")
        self.setMinimumWidth(560)
        self._build()
        self._select_kind(settings.value("kind", "mp4"))
        self._show_folder()

    def _build(self):
        title = QLabel("ClipJar", objectName="title")
        subtitle = QLabel("Save a YouTube video to your computer.", objectName="subtitle")

        self.link = QLineEdit(placeholderText="https://www.youtube.com/watch?v=…")
        self.link.setAccessibleName("YouTube link")
        self.link.returnPressed.connect(self._primary_clicked)
        self.paste = QPushButton("Paste")
        self.paste.clicked.connect(lambda: self.link.setText(QGuiApplication.clipboard().text().strip()))

        self.kinds = {
            "mp4": QPushButton("Video (MP4)", objectName="kind", checkable=True),
            "mp3": QPushButton("Audio only (MP3)", objectName="kind", checkable=True),
        }
        group = QButtonGroup(self)
        kind_row = QHBoxLayout()
        for kind, button in self.kinds.items():
            group.addButton(button)
            button.clicked.connect(lambda _=False, k=kind: self._select_kind(k))
            kind_row.addWidget(button, 1)

        self.quality = DropDown()
        self.quality.setAccessibleName("Quality")
        self.folder_label = QLabel(objectName="folder")
        self.change_folder = QPushButton("Change…")
        self.change_folder.clicked.connect(self._choose_folder)

        self.primary = QPushButton("Download", objectName="primary")
        self.primary.clicked.connect(self._primary_clicked)

        self.bar = QProgressBar(textVisible=False)
        self.status = QLabel(objectName="status", wordWrap=True)
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setAlignment(Qt.AlignmentFlag.AlignTop)
        # Reserve room for long messages; otherwise Qt squashes the widgets above to fit them.
        self.status.ensurePolished()
        self.status.setMinimumHeight(self.status.fontMetrics().lineSpacing() * 4)
        policy = self.bar.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.bar.setSizePolicy(policy)
        self.open_folder = QPushButton("Open folder")
        self.open_folder.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.folder))))
        self.details = QPushButton("Details")
        self.details.clicked.connect(self._show_details)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(10)
        layout.addWidget(title)
        layout.addWidget(subtitle)
        layout.addSpacing(12)
        layout.addWidget(QLabel("Video link", objectName="heading"))
        layout.addLayout(self._row(self.link, self.paste))
        layout.addSpacing(8)
        layout.addWidget(QLabel("Save as", objectName="heading"))
        layout.addLayout(kind_row)
        layout.addSpacing(8)
        layout.addWidget(QLabel("Quality", objectName="heading"))
        layout.addWidget(self.quality)
        layout.addSpacing(8)
        layout.addWidget(QLabel("Save to", objectName="heading"))
        layout.addLayout(self._row(self.folder_label, self.change_folder))
        layout.addSpacing(14)
        layout.addWidget(self.primary)
        layout.addWidget(self.bar)
        layout.addLayout(self._row(self.status, self.open_folder, self.details))
        layout.addStretch()
        for widget in (self.bar, self.open_folder, self.details):
            widget.hide()

    @staticmethod
    def _row(main: QWidget, *others: QWidget) -> QHBoxLayout:
        row = QHBoxLayout()
        row.addWidget(main, 1)
        for widget in others:
            row.addWidget(widget)
        return row

    def _kind(self) -> str:
        return next(kind for kind, button in self.kinds.items() if button.isChecked())

    def _select_kind(self, kind: str):
        self.kinds[kind].setChecked(True)
        self.settings.setValue("kind", kind)
        self.quality.clear()
        for label, value in QUALITIES[kind]:
            self.quality.addItem(label, value)

    def _choose_folder(self):
        chosen = QFileDialog.getExistingDirectory(self, "Choose where to save", str(self.folder))
        if chosen:
            self.folder = Path(chosen)
            self.settings.setValue("folder", chosen)
            self._show_folder()

    def _show_folder(self):
        text = self.folder_label.fontMetrics().elidedText(
            str(self.folder), Qt.TextElideMode.ElideMiddle, 340)
        self.folder_label.setText(text)
        self.folder_label.setToolTip(str(self.folder))

    def _primary_clicked(self):
        if self.thread:
            self.thread.cancel_requested.set()
            self.primary.setEnabled(False)
            self._set_status("Cancelling…")
            return
        url = engine.video_url(self.link.text())
        if not url:
            self._set_status("That doesn't look like a link to a YouTube video. Open the video on "
                             "YouTube, copy its link, then click Paste.", error=True)
            self.link.setFocus()
            return
        self._start(engine.Request(url, self.folder, self._kind(), self.quality.currentData()))

    def _start(self, request: engine.Request):
        self.thread = DownloadThread(request, self)
        self.thread.title_found.connect(self._title_found)
        self.thread.progressed.connect(self._progressed)
        self.thread.converting.connect(self._converting)
        self.thread.saved.connect(self._saved)
        self.thread.failed.connect(self._failed)
        self.thread.cancelled.connect(lambda: self._finish("Cancelled. Nothing was saved."))
        self._set_busy(True)
        self._set_status("Finding the video…")
        self.bar.setRange(0, 0)
        self.thread.start()

    def _title_found(self, title: str):
        if not self.thread.cancel_requested.is_set():
            self._set_status(f"Downloading “{title}”")

    def _progressed(self, fraction: float):
        self.bar.setRange(0, 1000)
        self.bar.setValue(round(fraction * 1000))

    def _converting(self):
        self.bar.setRange(0, 0)
        self.primary.setEnabled(False)
        self._set_status("Almost done, preparing your file…")

    def _saved(self, path: str):
        self._finish(f"Saved “{Path(path).name}”")
        self.link.clear()
        self.open_folder.show()

    def _failed(self, message: str, detail: str):
        self._finish(message, error=True)
        self.error_detail = detail
        self.details.setVisible(bool(detail))

    def _finish(self, message: str, error: bool = False):
        self.thread.wait()
        self.thread.deleteLater()
        self.thread = None
        self._set_busy(False)
        self._set_status(message, error)

    def _set_busy(self, busy: bool):
        for widget in (self.link, self.paste, self.quality, self.change_folder, *self.kinds.values()):
            widget.setEnabled(not busy)
        self.primary.setEnabled(True)
        self.primary.setText("Cancel" if busy else "Download")
        self.bar.setVisible(busy)

    def _set_status(self, text: str, error: bool = False):
        self.open_folder.hide()
        self.details.hide()
        self.status.setProperty("error", error)
        self.status.style().polish(self.status)
        self.status.setText(text)

    def _show_details(self):
        box = QMessageBox(self)
        box.setWindowTitle("Error details")
        box.setTextFormat(Qt.TextFormat.PlainText)
        box.setText(self.error_detail)
        box.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.exec()

    def closeEvent(self, event):
        if self.thread:
            self.hide()
            self.thread.cancel_requested.set()
            self.thread.wait()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("ClipJar")
    app.setWindowIcon(QIcon(str(Path(__file__).with_name("icon.png"))))
    app.setStyle("Fusion")
    app.setStyleSheet(STYLE)
    window = MainWindow(QSettings("ClipJar", "ClipJar"))
    window.show()
    if "--self-test" in sys.argv:
        app.processEvents()
        engine.self_test()
        return
    sys.exit(app.exec())
