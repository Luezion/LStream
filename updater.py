"""Atualização automática do LStream via GitHub Releases."""
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import zipfile

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QProgressBar, QPushButton,
                               QTextBrowser, QVBoxLayout)

import net
from i18n import lang, tr
from version import UPDATE_REPO, __version__

API = f"https://api.github.com/repos/{UPDATE_REPO}/releases/latest"
ASSET_NAME = "LStream-windows.zip"
UA = {"User-Agent": f"LStream/{__version__}", "Accept": "application/vnd.github+json"}

FROZEN = getattr(sys, "frozen", False) or "__compiled__" in globals()
APP_DIR = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(os.path.abspath(__file__))


def parse_version(v):
    nums = re.findall(r"\d+", v or "")
    return tuple(int(n) for n in nums[:3]) + (0,) * (3 - len(nums[:3]))


def is_newer(remote, local=__version__):
    return parse_version(remote) > parse_version(local)


def latest_release():
    req = urllib.request.Request(API, headers=UA)
    try:
        with net.urlopen(req, timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise OSError(f"GitHub HTTP {e.code}") from e
    except (urllib.error.URLError, TimeoutError, ValueError) as e:
        raise OSError(str(e)) from e
    download = None
    if FROZEN:
        for a in data.get("assets") or []:
            if a.get("name") == ASSET_NAME:
                download = a.get("browser_download_url")
    else:
        download = data.get("zipball_url")
    return {
        "version": (data.get("tag_name") or "").lstrip("vV"),
        "notes": data.get("body") or "",
        "url": data.get("html_url") or f"https://github.com/{UPDATE_REPO}/releases/latest",
        "download": download,
    }


_LANG_HEADINGS = {"en": "english", "es": "español", "pt": "português"}


def localized_notes(body):
    if "###" not in (body or ""):
        return body
    want = _LANG_HEADINGS.get(lang(), "english")
    sections, cur = {}, None
    for line in body.splitlines():
        if line.startswith("### "):
            cur = line[4:].strip().lower()
            sections[cur] = []
        elif cur is not None:
            sections[cur].append(line)
    for name, lines in sections.items():
        if name.startswith(want):
            return "\n".join(lines).strip()
    first = sections.get("english") or next(iter(sections.values()), [])
    return "\n".join(first).strip() or body


class _Signals(QObject):
    checked = Signal(object, str)
    progress = Signal(int, int)
    finished = Signal(bool, str)


def check_async(callback):
    sig = _Signals()
    sig.checked.connect(callback)
    sig._keep = sig  # noqa: SLF001

    def work():
        try:
            rel = latest_release()
            sig.checked.emit(rel, "")
        except OSError as e:
            sig.checked.emit(None, str(e))

    threading.Thread(target=work, daemon=True).start()
    return sig


def _find_root(folder, marker):
    for root, _dirs, files in os.walk(folder):
        if marker in files:
            return root
    return None


def _download_and_prepare(url, sig):
    tmp = tempfile.mkdtemp(prefix="lstream-update-")
    zpath = os.path.join(tmp, "update.zip")
    req = urllib.request.Request(url, headers={"User-Agent": UA["User-Agent"]})
    with net.urlopen(req, timeout=30) as r, open(zpath, "wb") as f:
        total = int(r.headers.get("Content-Length") or 0)
        got = 0
        while True:
            chunk = r.read(256 * 1024)
            if not chunk:
                break
            f.write(chunk)
            got += len(chunk)
            sig.progress.emit(got, total)
    out = os.path.join(tmp, "new")
    with zipfile.ZipFile(zpath) as z:
        for name in z.namelist():
            target = os.path.realpath(os.path.join(out, name))
            if not target.startswith(os.path.realpath(out) + os.sep) and target != os.path.realpath(out):
                raise OSError(tr("upd.bad_file"))
        z.extractall(out)
    src = _find_root(out, "LStream.exe" if FROZEN else "main.py")
    if not src:
        raise OSError(tr("upd.missing_files"))
    return tmp, src


def _write_script(tmp, src):
    pid = os.getpid()
    bat = os.path.join(tmp, "aplicar.bat")
    if FROZEN:
        restart = f'start "" "{os.path.join(APP_DIR, "LStream.exe")}"'
    else:
        py = os.path.join(APP_DIR, ".venv", "Scripts", "python.exe")
        pyw = os.path.join(APP_DIR, ".venv", "Scripts", "pythonw.exe")
        restart = (f'"{py}" -m pip install -q -r "{os.path.join(APP_DIR, "requirements.txt")}"\r\n'
                   f'cd /d "{APP_DIR}"\r\nstart "" "{pyw}" main.py')
    lines = [
        "@echo off",
        "chcp 65001 >nul",
        "set n=0",
        ":espera",
        f'tasklist /FI "PID eq {pid}" /NH 2>nul | find " {pid} " >nul || goto pronto',
        "set /a n+=1",
        f"if %n% geq 15 taskkill /PID {pid} /F >nul 2>&1",
        "ping -n 2 127.0.0.1 >nul",
        "goto espera",
        ":pronto",
        "ping -n 2 127.0.0.1 >nul",
        f'robocopy "{src}" "{APP_DIR}" /E /XD .git .venv /R:5 /W:1 /NFL /NDL /NJH /NJS /NP >nul',
        restart,
        f'(goto) 2>nul & rmdir /s /q "{tmp}"',
    ]
    with open(bat, "w", encoding="utf-8") as f:
        f.write("\r\n".join(lines) + "\r\n")
    vbs = os.path.join(tmp, "aplicar.vbs")
    with open(vbs, "w", encoding="utf-16") as f:
        f.write('CreateObject("WScript.Shell").Run "cmd /c """ & "' + bat.replace('"', '""')
                + '" & """", 0, False\r\n')
    return vbs


def can_write_app_dir():
    try:
        test = os.path.join(APP_DIR, ".lstream-write-test")
        with open(test, "w") as f:
            f.write("ok")
        os.remove(test)
        return True
    except OSError:
        return False


STYLE = """
QDialog { background: #101218; color: #F3F5FA; font-family: 'Segoe UI'; font-size: 13px; }
QLabel { color: #F3F5FA; }
QLabel#title { font-size: 19px; font-weight: 600; }
QLabel#sub { color: #8B95A9; }
QTextBrowser { background: #141720; border: 1px solid #212635; border-radius: 10px; padding: 8px; color: #F3F5FA; }
QPushButton { background: #1B1F2B; border: 1px solid #2D3448; border-radius: 8px; padding: 7px 14px; color: #F3F5FA; }
QPushButton:hover { border-color: #3B82F6; }
QPushButton#primary { background: #3B82F6; color: #FFFFFF; border: none; font-weight: 600; }
QPushButton#primary:disabled { background: #172542; color: #5F687D; }
QProgressBar { background: #1B1F2B; border: none; border-radius: 4px; height: 8px; text-align: center; color: transparent; }
QProgressBar::chunk { background: #3B82F6; border-radius: 4px; }
"""


class UpdateDialog(QDialog):
    def __init__(self, release, cfg, on_quit, quiet=False):
        super().__init__(None, Qt.Window if quiet else Qt.Window | Qt.WindowStaysOnTopHint)
        if quiet:
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.release, self.cfg, self.on_quit = release, cfg, on_quit
        self.setWindowTitle(tr("upd.window"))
        self.setStyleSheet(STYLE)
        self.resize(480, 420)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        t = QLabel(tr("upd.new", v=release["version"]))
        t.setObjectName("title")
        v.addWidget(t)
        s = QLabel(tr("upd.current", v=__version__))
        s.setObjectName("sub")
        v.addWidget(s)
        notes = QTextBrowser()
        notes.setOpenExternalLinks(True)
        notes.setMarkdown(localized_notes(release["notes"]) or tr("upd.default_notes"))
        v.addWidget(notes, 1)
        self.bar = QProgressBar()
        self.bar.setVisible(False)
        v.addWidget(self.bar)
        self.msg = QLabel("")
        self.msg.setObjectName("sub")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        row = QHBoxLayout()
        self.skip_btn = QPushButton(tr("upd.skip"))
        self.later_btn = QPushButton(tr("upd.later"))
        self.go_btn = QPushButton(tr("upd.now"))
        self.go_btn.setObjectName("primary")
        row.addWidget(self.skip_btn)
        row.addStretch(1)
        row.addWidget(self.later_btn)
        row.addWidget(self.go_btn)
        v.addLayout(row)
        self.skip_btn.clicked.connect(self._skip)
        self.later_btn.clicked.connect(self.close)
        self.go_btn.clicked.connect(self._update)
        if not release.get("download"):
            self.go_btn.setText(tr("upd.open_page"))
        elif not can_write_app_dir():
            self.msg.setText(tr("upd.no_write"))
            self.go_btn.setText(tr("upd.open_page"))
            self.release = dict(release, download=None)

    def _skip(self):
        self.cfg["skip_version"] = self.release["version"]
        self.cfg.save()
        self.close()

    def _update(self):
        if not self.release.get("download"):
            import webbrowser
            webbrowser.open(self.release["url"])
            self.close()
            return
        for b in (self.go_btn, self.later_btn, self.skip_btn):
            b.setEnabled(False)
        self.bar.setVisible(True)
        self.bar.setRange(0, 0)
        self.msg.setText(tr("upd.downloading"))
        sig = _Signals(self)
        sig.progress.connect(self._progress)
        sig.finished.connect(self._done)
        url = self.release["download"]

        def work():
            try:
                tmp, src = _download_and_prepare(url, sig)
                sig.finished.emit(True, _write_script(tmp, src))
            except (OSError, zipfile.BadZipFile, urllib.error.URLError) as e:
                sig.finished.emit(False, str(e))

        threading.Thread(target=work, daemon=True).start()

    def _progress(self, got, total):
        if total > 0:
            self.bar.setRange(0, total)
            self.bar.setValue(got)
            self.msg.setText(tr("upd.progress", a=got / 1e6, b=total / 1e6))
        else:
            self.msg.setText(tr("upd.progress_unknown", a=got / 1e6))

    def _done(self, ok, info):
        if not ok:
            self.bar.setVisible(False)
            self.msg.setText(tr("upd.failed", e=info))
            for b in (self.go_btn, self.later_btn, self.skip_btn):
                b.setEnabled(True)
            return
        self.msg.setText(tr("upd.installing"))
        flags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        subprocess.Popen(["wscript.exe", "//B", "//Nologo", info], creationflags=flags, close_fds=True)
        self.on_quit()


class Updater(QObject):
    def __init__(self, cfg, on_quit, notify=None):
        super().__init__()
        self.cfg, self.on_quit, self.notify = cfg, on_quit, notify
        self.dialog = None
        self._sig = None

    def check(self, manual=False):
        if not manual and not self.cfg.get("auto_update", True):
            return

        def got(rel, err):
            if rel and is_newer(rel["version"]):
                if not manual and self.cfg.get("skip_version") == rel["version"]:
                    return
                self.show(rel, quiet=not manual)
            elif manual and self.notify:
                if err:
                    self.notify(tr("upd.check_failed", e=err))
                else:
                    self.notify(tr("upd.up_to_date", v=__version__))

        self._sig = check_async(got)

    def show(self, rel, quiet=False):
        if self.dialog and self.dialog.isVisible():
            if not quiet:
                self.dialog.raise_()
                self.dialog.activateWindow()
            return
        self.dialog = UpdateDialog(rel, self.cfg, self.on_quit, quiet)
        self.dialog.show()
        if quiet:
            self.dialog.lower()
            if self.notify:
                self.notify(tr("upd.available", v=rel["version"]))
        else:
            self.dialog.raise_()
            self.dialog.activateWindow()
