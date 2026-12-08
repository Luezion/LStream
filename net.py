"""Conexões seguras (HTTPS) com certificados do Windows + certifi."""
import os
import shutil
import ssl
import subprocess
import sys
import urllib.error
import urllib.request

_ctx = None


def ssl_context():
    global _ctx
    if _ctx is None:
        ctx = ssl.create_default_context()
        try:
            import certifi
            ctx.load_verify_locations(certifi.where())
        except Exception:  # noqa: BLE001
            pass
        _ctx = ctx
    return _ctx


def urlopen(req, timeout=10):
    return urllib.request.urlopen(req, timeout=timeout, context=ssl_context())


BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/131.0.0.0 Safari/537.36")


def fetch(url, data=None, headers=None, timeout=12, curl_fallback=False, only_curl=False):
    h = {"User-Agent": BROWSER_UA, "Accept-Language": "pt-BR,pt;q=0.9,en;q=0.8", "Accept": "*/*"}
    h.update(headers or {})
    if only_curl:
        alt = _curl(url, h, data, timeout)
        if alt is not None:
            return alt
    req = urllib.request.Request(url, data=data, headers=h, method="POST" if data is not None else "GET")
    status, body = 0, b""
    try:
        with urlopen(req, timeout=timeout) as r:
            status, body = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, body = e.code, e.read() if hasattr(e, "read") else b""
    except Exception:  # noqa: BLE001
        status = 0
    if curl_fallback and status in (0, 403, 429, 503):
        alt = _curl(url, h, data, timeout)
        if alt is not None:
            return alt
    return status, body


def _curl(url, headers, data, timeout):
    exe = shutil.which("curl") or (os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "curl.exe")
                                   if sys.platform == "win32" else None)
    if not exe or not os.path.exists(exe):
        return None
    cmd = [exe, "-s", "-L", "--compressed", "-m", str(timeout), "-w", "\n%{http_code}"]
    for k, v in headers.items():
        cmd += ["-H", f"{k}: {v}"]
    if data is not None:
        cmd += ["--data-binary", "@-"]
    cmd.append(url)
    try:
        p = subprocess.run(cmd, input=data, capture_output=True, timeout=timeout + 3,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = p.stdout
        body, _, code = out.rpartition(b"\n")
        return int(code or 0), body
    except Exception:  # noqa: BLE001
        return None
