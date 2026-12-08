"""Motor de retransmissão FFmpeg (MultistreamEngine + DestinationWorker).

Cada destino habilitado roda em seu próprio processo FFmpeg isolado, recebendo o fluxo FLV
do RTMPServer via stdin (pipe:0):
  - Modo "copy": `-c copy` (0% de peso extra na GPU/CPU)
  - Modo "vertical": crop 9:16 + scale 1080x1920 com encoder de hardware (NVENC/AMF/QSV) ou x264

Suporta RTMP e RTMPS (TLS), ligar/desligar qualquer destino no meio da live sem afetar
os demais, telemetria individual (-progress pipe:1) e reconexão automática com backoff.
"""
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass

from config import data_dir, resource_path
from rtmp_server import RTMPServer

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0


def find_ffmpeg(custom_path=""):
    """Procura ffmpeg.exe: caminho customizado -> pasta do app -> %APPDATA% -> PATH."""
    candidates = []
    if custom_path:
        candidates.append(custom_path)
    candidates.extend([
        resource_path("ffmpeg.exe"),
        resource_path("ffmpeg", "ffmpeg.exe"),
        os.path.join(data_dir(), "bin", "ffmpeg.exe"),
    ])
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    found = shutil.which("ffmpeg")
    if found:
        return found
    return ""


def probe_ffmpeg(ffmpeg_path):
    """Retorna (version_str, encoders_set) ou ('', set()) se indisponível."""
    if not ffmpeg_path:
        return "", set()
    version = ""
    encoders = set()
    try:
        p = subprocess.run([ffmpeg_path, "-version"], capture_output=True, text=True, timeout=5,
                           creationflags=CREATE_NO_WINDOW)
        first = (p.stdout or "").splitlines()[0] if p.stdout else ""
        m = re.search(r"ffmpeg version\s+([^\s]+)", first, re.I)
        version = m.group(1) if m else first[:32]
    except Exception:  # noqa: BLE001
        return "", set()
    try:
        p = subprocess.run([ffmpeg_path, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=5,
                           creationflags=CREATE_NO_WINDOW)
        out = p.stdout or ""
        for enc in ("h264_nvenc", "h264_amf", "h264_qsv", "libx264"):
            if re.search(rf"\b{enc}\b", out):
                encoders.add(enc)
    except Exception:  # noqa: BLE001
        pass
    return version, encoders


def build_rtmp_target(url, key):
    """Combina URL RTMP/RTMPS + stream key de forma segura."""
    u = (url or "").strip()
    k = (key or "").strip()
    if not u:
        return ""
    if not k:
        return u
    if u.endswith("/"):
        return u + k
    return f"{u}/{k}"


def mask_secret(text, secret):
    if not text or not secret or len(secret) < 4:
        return text
    return text.replace(secret, "***")


@dataclass
class DestStatus:
    dest_id: str
    state: str = "stopped"  # stopped | waiting | connecting | live | reconnecting | error
    bitrate_kbps: float = 0.0
    fps: float = 0.0
    uptime_sec: float = 0.0
    error: str = ""
    retries: int = 0


class DestinationWorker:
    """Gerencia o ciclo de vida de 1 destino (thread + processo FFmpeg + reconexão)."""

    def __init__(self, engine, dest_cfg):
        self.engine = engine
        self.dest = dict(dest_cfg)
        self.dest_id = self.dest["id"]
        self.status = DestStatus(dest_id=self.dest_id)
        self._stop_evt = threading.Event()
        self._thread = None
        self._proc = None
        self._sub = None
        self._lock = threading.Lock()

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._stop_evt.clear()
        self._thread = threading.Thread(target=self._run, name=f"Relay-{self.dest_id}", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_evt.set()
        self._kill_proc()
        if self._sub is not None:
            self.engine.server.unsubscribe(self.dest_id)
            self._sub = None
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None
        self._update(state="stopped", bitrate_kbps=0.0, fps=0.0, uptime_sec=0.0, error="", retries=0)

    def _kill_proc(self):
        with self._lock:
            p = self._proc
            self._proc = None
        if p is not None:
            try:
                if p.stdin:
                    p.stdin.close()
            except Exception:  # noqa: BLE001
                pass
            try:
                p.terminate()
                p.wait(timeout=2.0)
            except Exception:  # noqa: BLE001
                try:
                    p.kill()
                except Exception:  # noqa: BLE001
                    pass

    def _update(self, **kw):
        with self._lock:
            for k, v in kw.items():
                setattr(self.status, k, v)
            snap = DestStatus(**self.status.__dict__)
        self.engine.emit_dest_status(snap)

    def _pick_vertical_encoder(self):
        pref = self.engine.cfg.get("vertical_encoder", "auto")
        avail = self.engine.ffmpeg_encoders
        mapping = {"nvenc": "h264_nvenc", "amf": "h264_amf", "qsv": "h264_qsv", "x264": "libx264"}
        if pref in mapping and mapping[pref] in avail:
            return mapping[pref]
        for cand in ("h264_nvenc", "h264_amf", "h264_qsv", "libx264"):
            if cand in avail:
                return cand
        return "libx264"

    def _build_cmd(self, ffmpeg_exe, target):
        cmd = [
            ffmpeg_exe,
            "-hide_banner",
            "-loglevel", "warning",
            "-nostats",
            "-progress", "pipe:1",
            "-fflags", "+genpts",
            "-f", "flv",
            "-i", "pipe:0",
        ]
        if self.dest.get("mode") == "vertical":
            enc = self._pick_vertical_encoder()
            br = int(self.dest.get("vertical_bitrate", 4500))
            vf = "crop=ih*9/16:ih:(iw-ih*9/16)/2:0,scale=1080:1920:flags=bilinear"
            cmd += ["-vf", vf, "-c:v", enc, "-b:v", f"{br}k", "-maxrate", f"{br}k", "-bufsize", f"{br * 2}k", "-g", "60"]
            if enc == "h264_nvenc":
                cmd += ["-preset", "p4", "-tune", "ll"]
            elif enc == "libx264":
                cmd += ["-preset", "veryfast", "-tune", "zerolatency"]
            cmd += ["-c:a", "copy"]
        else:
            cmd += ["-c", "copy"]
        cmd += ["-f", "flv", "-flvflags", "no_duration_filesize", target]
        return cmd

    def _run(self):
        name = self.dest.get("name") or self.dest_id
        url = (self.dest.get("url") or "").strip()
        key = (self.dest.get("key") or "").strip()
        target = build_rtmp_target(url, key)
        if not target:
            self._update(state="error", error="Missing URL")
            self.engine.log(self.dest_id, f"[{name}] Missing RTMP/RTMPS URL")
            return

        ffmpeg_exe = self.engine.ffmpeg_path
        if not ffmpeg_exe:
            self._update(state="error", error="FFmpeg not found")
            self.engine.log(self.dest_id, f"[{name}] FFmpeg executable not found")
            return

        retries = 0
        base_delay = max(1, int(self.engine.cfg.get("reconnect_delay", 3)))

        while not self._stop_evt.is_set():
            if not self.engine.server.is_live():
                self._update(state="waiting", bitrate_kbps=0.0, fps=0.0, uptime_sec=0.0, error="")
                self._stop_evt.wait(0.4)
                continue

            self._update(state="reconnecting" if retries > 0 else "connecting", error="", retries=retries)
            self.engine.log(self.dest_id, f"[{name}] Connecting to {mask_secret(url, key)} (mode={self.dest.get('mode', 'copy')})...")

            cmd = self._build_cmd(ffmpeg_exe, target)
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    bufsize=0,
                    creationflags=CREATE_NO_WINDOW,
                )
            except OSError as e:
                self._update(state="error", error=str(e))
                self.engine.log(self.dest_id, f"[{name}] Failed to launch FFmpeg: {e}")
                return

            with self._lock:
                self._proc = proc

            sub = self.engine.server.subscribe(self.dest_id)
            self._sub = sub

            last_err = [""]
            started_at = [0.0]

            # Thread 1: lê stderr do FFmpeg (mascarando a stream key)
            def read_stderr():
                try:
                    for raw in iter(proc.stderr.readline, b""):
                        line = mask_secret(raw.decode("utf-8", "replace").strip(), key)
                        if line:
                            last_err[0] = line
                            self.engine.log(self.dest_id, f"[{name}] {line}")
                except Exception:  # noqa: BLE001
                    pass

            # Thread 2: lê -progress pipe:1 (bitrate, fps, uptime)
            def read_progress():
                cur_br = 0.0
                cur_fps = 0.0
                went_live = False
                try:
                    for raw in iter(proc.stdout.readline, b""):
                        line = raw.decode("utf-8", "replace").strip()
                        if "=" not in line:
                            continue
                        k, v = line.split("=", 1)
                        if k == "bitrate":
                            m = re.search(r"([\d.]+)\s*kbits/s", v)
                            if m:
                                cur_br = float(m.group(1))
                        elif k == "fps":
                            try:
                                cur_fps = float(v)
                            except ValueError:
                                pass
                        elif k == "progress":
                            if not went_live and (cur_br > 0 or cur_fps > 0):
                                went_live = True
                                started_at[0] = time.monotonic()
                                self.engine.log(self.dest_id, f"[{name}] Live!")
                            if went_live:
                                up = max(0.0, time.monotonic() - started_at[0])
                                self._update(state="live", bitrate_kbps=cur_br, fps=cur_fps, uptime_sec=up, retries=0)
                            if v == "end":
                                break
                except Exception:  # noqa: BLE001
                    pass

            t_err = threading.Thread(target=read_stderr, daemon=True)
            t_prog = threading.Thread(target=read_progress, daemon=True)
            t_err.start()
            t_prog.start()

            # Loop principal: bomba os pacotes FLV do RTMPServer para o stdin do FFmpeg
            try:
                while not self._stop_evt.is_set() and proc.poll() is None and self.engine.server.is_live():
                    try:
                        chunk = sub.q.get(timeout=0.3)
                    except queue.Empty:
                        continue
                    if chunk is None:
                        break
                    try:
                        proc.stdin.write(chunk)
                    except (BrokenPipeError, OSError):
                        break
            finally:
                self.engine.server.unsubscribe(self.dest_id)
                self._sub = None
                self._kill_proc()
                t_err.join(timeout=1.0)
                t_prog.join(timeout=1.0)

            if self._stop_evt.is_set():
                break

            if not self.engine.server.is_live():
                # OBS parou a transmissão; volta para "waiting" sem contar como erro
                retries = 0
                self._update(state="waiting", bitrate_kbps=0.0, fps=0.0, uptime_sec=0.0, error="")
                continue

            # FFmpeg caiu enquanto o OBS ainda está transmitindo
            if started_at[0] > 0 and (time.monotonic() - started_at[0]) > 20:
                retries = 0
            retries += 1
            err_text = last_err[0] or "Connection closed"
            self.engine.log(self.dest_id, f"[{name}] Disconnected ({err_text})")

            if not self.engine.cfg.get("auto_reconnect", True):
                self._update(state="error", bitrate_kbps=0.0, fps=0.0, uptime_sec=0.0, error=err_text, retries=retries)
                return

            delay = min(15, base_delay * (2 ** min(retries - 1, 3)))
            self._update(state="reconnecting", bitrate_kbps=0.0, fps=0.0, uptime_sec=0.0, error=err_text, retries=retries)
            self.engine.log(self.dest_id, f"[{name}] Reconnecting in {delay}s...")
            self._stop_evt.wait(delay)


class MultistreamEngine:
    """Orquestra o RTMPServer + todos os DestinationWorkers."""

    def __init__(self, cfg, on_log=None, on_dest_status=None, on_ingest_state=None):
        self.cfg = cfg
        self._on_log = on_log
        self._on_dest_status = on_dest_status
        self._on_ingest_state = on_ingest_state

        self.logs = deque(maxlen=600)  # (timestamp_str, source_id, message)
        self._lock = threading.Lock()
        self._workers = {}  # dest_id -> DestinationWorker

        self.ffmpeg_path = ""
        self.ffmpeg_version = ""
        self.ffmpeg_encoders = set()
        self.refresh_ffmpeg()

        self.server = RTMPServer(on_log=self.log, on_ingest_state=self._handle_ingest_state)
        self._apply_server_cfg()

    def refresh_ffmpeg(self):
        self.ffmpeg_path = find_ffmpeg(self.cfg.get("ffmpeg_path", ""))
        self.ffmpeg_version, self.ffmpeg_encoders = probe_ffmpeg(self.ffmpeg_path)
        return bool(self.ffmpeg_path)

    def _apply_server_cfg(self):
        self.server.configure(
            host=self.cfg.get("rtmp_host", "127.0.0.1"),
            port=self.cfg.get("rtmp_port", 1935),
            app_name=self.cfg.get("rtmp_app", "live"),
            expected_key=self.cfg.get("rtmp_key", "lstream"),
            accept_any_key=self.cfg.get("accept_any_key", True),
        )

    def log(self, source_id, message):
        ts = time.strftime("%H:%M:%S")
        entry = (ts, source_id, message)
        self.logs.append(entry)
        if self._on_log:
            self._on_log(entry)

    def emit_dest_status(self, status):
        if self._on_dest_status:
            self._on_dest_status(status)

    def _handle_ingest_state(self, live):
        if live and self.cfg.get("auto_relay_on_ingest", True):
            self.sync_destinations()
        if self._on_ingest_state:
            self._on_ingest_state(live)

    def start_server(self):
        self._apply_server_cfg()
        ok = self.server.start()
        if ok:
            self.sync_destinations()
        return ok

    def stop_server(self):
        self.stop_all_destinations()
        self.server.stop()

    def restart_server(self):
        self.stop_server()
        return self.start_server()

    def sync_destinations(self):
        """Garante que cada destino habilitado tenha um worker rodando e os desabilitados parem."""
        if not self.server.is_running():
            return
        dests = {d["id"]: d for d in self.cfg.get("destinations", [])}
        with self._lock:
            existing_ids = list(self._workers.keys())
        # Para workers removidos ou desabilitados
        for did in existing_ids:
            d = dests.get(did)
            if d is None or not d.get("enabled"):
                self.stop_destination(did)
        # Inicia workers habilitados que ainda não estão rodando
        for did, d in dests.items():
            if d.get("enabled"):
                with self._lock:
                    running = did in self._workers
                if not running:
                    self.start_destination(d)

    def start_destination(self, dest_cfg):
        did = dest_cfg["id"]
        self.stop_destination(did)
        worker = DestinationWorker(self, dest_cfg)
        with self._lock:
            self._workers[did] = worker
        worker.start()

    def stop_destination(self, dest_id):
        with self._lock:
            worker = self._workers.pop(dest_id, None)
        if worker:
            worker.stop()
        else:
            self.emit_dest_status(DestStatus(dest_id=dest_id, state="stopped"))

    def stop_all_destinations(self):
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
        for w in workers:
            w.stop()

    def dest_status(self, dest_id):
        with self._lock:
            w = self._workers.get(dest_id)
            if w:
                return DestStatus(**w.status.__dict__)
        return DestStatus(dest_id=dest_id, state="stopped")

    def active_live_count(self):
        with self._lock:
            return sum(1 for w in self._workers.values() if w.status.state == "live")

    def shutdown(self):
        self.stop_server()
