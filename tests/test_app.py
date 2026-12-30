import time

import pytest
from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QApplication

from clipjar import engine
from clipjar.app import MainWindow


@pytest.fixture(scope="session")
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(qapp, tmp_path):
    settings = QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat)
    settings.setValue("folder", str(tmp_path / "out"))
    window = MainWindow(settings)
    window.show()
    yield window
    window.close()


def wait_until_idle(qapp, window):
    deadline = time.monotonic() + 60
    while window.thread and time.monotonic() < deadline:
        qapp.processEvents()
        time.sleep(0.01)
    assert window.thread is None


def test_bad_link_is_explained_without_starting(window):
    window.link.setText("not a link")
    window.primary.click()
    assert window.thread is None
    assert "doesn't look like" in window.status.text()


def test_switching_kind_changes_qualities_and_is_remembered(window):
    window.kinds["mp3"].click()
    assert window.quality.currentData() == 192
    assert MainWindow(window.settings)._kind() == "mp3"


def test_successful_download(qapp, window, site):
    window._start(engine.Request(f"{site}/page.html", window.folder, "mp3", 192))
    assert window.primary.text() == "Cancel" and not window.link.isEnabled()
    wait_until_idle(qapp, window)
    assert "Saved" in window.status.text()
    assert window.open_folder.isVisible() and window.primary.text() == "Download"
    assert [p.suffix for p in window.folder.iterdir()] == [".mp3"]


def test_failed_download_offers_details(qapp, window, site):
    window._start(engine.Request(f"{site}/missing.mp4", window.folder, "mp4", None))
    wait_until_idle(qapp, window)
    assert window.details.isVisible() and "404" in window.error_detail
    assert window.primary.isEnabled()


def test_cancel(qapp, window, site):
    window._start(engine.Request(f"{site}/clip.mp4", window.folder, "mp4", None))
    window.primary.click()
    wait_until_idle(qapp, window)
    assert "Cancelled" in window.status.text()
    assert not list(window.folder.iterdir())
