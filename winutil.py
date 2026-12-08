"""Utilitários Win32 para o LStream: barra de título escura/clara nativa e iniciar com o Windows."""
import ctypes
import os
import sys

IS_WIN = sys.platform == "win32"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def set_dark_titlebar(widget, color_hex="#101218", dark=True):
    """Aplica cor nativa da barra de título no Windows 10/11 (modo escuro ou claro)."""
    if not IS_WIN:
        return
    try:
        dwmapi = ctypes.windll.dwmapi
        hwnd = int(widget.winId())
        val = ctypes.c_int(1 if dark else 0)
        for attr in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE
            dwmapi.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(val), ctypes.sizeof(val))
        h = color_hex.lstrip("#")
        if len(h) == 6:
            r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
            colorref = ctypes.c_uint32((b << 16) | (g << 8) | r)
            dwmapi.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(colorref), ctypes.sizeof(colorref))
    except Exception:  # noqa: BLE001
        pass


def autostart_command():
    if getattr(sys, "frozen", False) or "__compiled__" in globals():
        return f'"{sys.executable}"'
    base = os.path.dirname(os.path.abspath(__file__))
    pyw = os.path.join(base, ".venv", "Scripts", "pythonw.exe")
    if not os.path.exists(pyw):
        pyw = sys.executable.replace("python.exe", "pythonw.exe")
    return f'"{pyw}" "{os.path.join(base, "main.py")}"'


def set_autostart(on):
    """Liga/desliga abrir junto com o Windows (registro do usuário, sem precisar de administrador)."""
    if not IS_WIN:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
            if on:
                winreg.SetValueEx(k, "LStream", 0, winreg.REG_SZ, autostart_command())
            else:
                try:
                    winreg.DeleteValue(k, "LStream")
                except FileNotFoundError:
                    pass
        return True
    except OSError:
        return False
