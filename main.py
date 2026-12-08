"""LStream — Multistream desktop para Windows (Twitch, YouTube, Kick, TikTok e RTMP/RTMPS)."""
import os
import sys

from PySide6.QtCore import QLockFile, QTimer
from PySide6.QtGui import QAction, QIcon
from PySide6.QtWidgets import QApplication, QMenu, QMessageBox, QSystemTrayIcon

import i18n
import winutil
from config import Config, data_dir, resource_path
from i18n import tr
from relay import MultistreamEngine
from ui import EngineBridge, MainWindow
from updater import Updater
from version import __version__
from widgets import app_icon_pixmap


def make_icon():
    path = resource_path("icon.png")
    if os.path.exists(path):
        return QIcon(path)
    return QIcon(app_icon_pixmap(64))


def main():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:  # noqa: BLE001
            pass

    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    app.setApplicationName("LStream")

    cfg = Config()
    i18n.set_lang(cfg.get("language", "pt"))

    lock = QLockFile(os.path.join(data_dir(), "app.lock"))
    if not lock.tryLock(100):
        QMessageBox.information(None, "LStream", tr("msg.already_running"))
        return 0

    if cfg.get("autostart"):
        winutil.set_autostart(True)

    icon = make_icon()
    app.setWindowIcon(icon)

    bridge = EngineBridge()
    engine = MultistreamEngine(
        cfg,
        on_log=bridge.log_added.emit,
        on_dest_status=bridge.dest_status_changed.emit,
        on_ingest_state=bridge.ingest_state_changed.emit,
    )

    state = {"win": None}

    def notify(msg, ms=4000):
        tray.showMessage("LStream", msg, icon, ms)

    def quit_now():
        QTimer.singleShot(0, app.quit)
        QTimer.singleShot(4000, lambda: os._exit(0))

    updater = Updater(cfg, quit_now, notify)

    def rebuild_window():
        old = state["win"]
        page = old.nav.currentRow() if old else 0
        geo = old.geometry() if old else None
        was_visible = old.isVisible() if old else True
        if old is not None:
            old.closing_for_rebuild = True
            old.close()
            old.deleteLater()
        win = MainWindow(
            cfg,
            engine,
            bridge,
            on_language_changed=lambda: QTimer.singleShot(0, rebuild_window),
            on_check_update=lambda: updater.check(manual=True),
            on_notify=notify,
        )
        win.setWindowIcon(icon)
        state["win"] = win
        win.nav.setCurrentRow(min(page, win.stack.count() - 1))
        if geo is not None:
            win.setGeometry(geo)
        if was_visible:
            win.show()
            win.raise_()
            win.activateWindow()
        update_tray_texts()

    def open_window():
        win = state["win"]
        if win is None:
            rebuild_window()
            return
        win.show()
        win.raise_()
        win.activateWindow()

    # Bandeja do sistema
    tray = QSystemTrayIcon(icon)
    menu = QMenu()
    act_open = QAction()
    act_open.triggered.connect(open_window)
    act_srv = QAction()
    act_update = QAction()
    act_update.triggered.connect(lambda: updater.check(manual=True))
    act_quit = QAction()
    act_quit.triggered.connect(quit_now)

    def toggle_srv_from_tray():
        if engine.server.is_running():
            engine.stop_server()
        else:
            engine.start_server()
        update_tray_texts()
        if state["win"]:
            state["win"]._poll_stats()  # noqa: SLF001

    act_srv.triggered.connect(toggle_srv_from_tray)
    menu.addAction(act_open)
    menu.addAction(act_srv)
    menu.addSeparator()
    menu.addAction(act_update)
    menu.addSeparator()
    menu.addAction(act_quit)
    tray.setContextMenu(menu)
    tray.activated.connect(lambda r: open_window() if r in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick) else None)

    def update_tray_texts():
        act_open.setText(tr("tray.open"))
        act_srv.setText(tr("tray.stop") if engine.server.is_running() else tr("tray.start"))
        act_update.setText(tr("tray.update"))
        act_quit.setText(tr("tray.quit"))
        tray.setToolTip(f"LStream v{__version__}")

    update_tray_texts()
    tray.show()

    if cfg.get("auto_start_server", True):
        engine.start_server()
        update_tray_texts()

    rebuild_window()

    QTimer.singleShot(5000, updater.check)
    update_timer = QTimer()
    update_timer.timeout.connect(updater.check)
    update_timer.start(6 * 60 * 60 * 1000)

    def cleanup():
        cfg.save()
        engine.shutdown()
        tray.hide()

    app.aboutToQuit.connect(cleanup)
    code = app.exec()
    lock.unlock()
    os._exit(code)


if __name__ == "__main__":
    sys.exit(main())
