"""Configurações do LStream: valores padrão, presets de plataformas e salvar/carregar em JSON."""
import copy
import json
import os
import sys
import uuid

APP_NAME = "LStream"


def data_dir():
    base = os.environ.get("APPDATA") or os.path.join(os.path.expanduser("~"), ".config")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path


def resource_path(*parts):
    """Caminho de arquivos que vão junto com o app (funciona no exe do PyInstaller e do Nuitka)."""
    if getattr(sys, "_MEIPASS", None):
        base = sys._MEIPASS
    elif "__compiled__" in globals():
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(base, *parts)


CONFIG_FILE = os.path.join(data_dir(), "config.json")

# Presets de plataformas com URLs padrão RTMP/RTMPS e cor de destaque (mesma paleta do LChat)
PLATFORM_PRESETS = {
    "twitch": {
        "label": "Twitch",
        "accent": "#9146FF",
        "default_url": "rtmp://live.twitch.tv/app",
        "url_hint": "rtmp://live.twitch.tv/app",
    },
    "youtube": {
        "label": "YouTube",
        "accent": "#FF3333",
        "default_url": "rtmps://a.rtmps.youtube.com/live2",
        "url_hint": "rtmps://a.rtmps.youtube.com/live2",
    },
    "kick": {
        "label": "Kick",
        "accent": "#53FC18",
        "default_url": "rtmps://fa723fc1b171.global-contribute.live-video.net/app",
        "url_hint": "rtmps://fa723fc1b171.global-contribute.live-video.net/app",
    },
    "tiktok": {
        "label": "TikTok",
        "accent": "#FE2C55",
        "default_url": "",
        "url_hint": "rtmp://push-rtmp-l11-va01.tiktokcdn.com/stage",
    },
    "custom": {
        "label": "RTMP",
        "accent": "#3B82F6",
        "default_url": "",
        "url_hint": "rtmp://servidor.exemplo.com/live",
    },
}

VIDEO_MODES = [
    ("copy", "mode.copy"),
    ("vertical", "mode.vertical"),
]

VERTICAL_ENCODERS = [
    ("auto", "enc.auto"),
    ("nvenc", "NVIDIA NVENC"),
    ("amf", "AMD AMF"),
    ("qsv", "Intel QSV"),
    ("x264", "CPU (x264)"),
]


def make_destination(platform="custom", name="", url=None, key="", enabled=False, dest_id=None, removable=True):
    preset = PLATFORM_PRESETS.get(platform, PLATFORM_PRESETS["custom"])
    return {
        "id": dest_id or f"{platform}_{uuid.uuid4().hex[:8]}",
        "platform": platform if platform in PLATFORM_PRESETS else "custom",
        "name": name or preset["label"],
        "url": preset["default_url"] if url is None else url,
        "key": key,
        "enabled": bool(enabled),
        "mode": "copy",  # "copy" (-c copy, 0% GPU) ou "vertical" (9:16 1080x1920)
        "vertical_bitrate": 4500,
        "removable": bool(removable),
    }


def default_destinations():
    return [
        make_destination("twitch", "Twitch", enabled=False, dest_id="twitch", removable=False),
        make_destination("youtube", "YouTube", enabled=False, dest_id="youtube", removable=False),
        make_destination("kick", "Kick", enabled=False, dest_id="kick", removable=False),
        make_destination("tiktok", "TikTok", enabled=False, dest_id="tiktok", removable=False),
    ]


DEFAULTS = {
    "language": "pt",
    "theme": "dark",
    # Servidor RTMP local (Ingest do OBS)
    "rtmp_host": "127.0.0.1",
    "rtmp_port": 1935,
    "rtmp_app": "live",
    "rtmp_key": "lstream",
    "accept_any_key": True,
    "auto_start_server": True,
    "auto_relay_on_ingest": True,
    # Reconexão e motor FFmpeg
    "ffmpeg_path": "",
    "auto_reconnect": True,
    "reconnect_delay": 3,
    "vertical_encoder": "auto",
    # Comportamento do app
    "minimize_to_tray": True,
    "autostart": False,
    "auto_update": True,
    "skip_version": "",
    # Destinos configurados
    "destinations": default_destinations(),
}


def _normalize_destination(raw):
    plat = raw.get("platform", "custom")
    base = make_destination(
        platform=plat,
        name=raw.get("name", ""),
        url=raw.get("url", ""),
        key=raw.get("key", ""),
        enabled=raw.get("enabled", False),
        dest_id=raw.get("id"),
        removable=raw.get("removable", plat == "custom"),
    )
    if raw.get("mode") in ("copy", "vertical"):
        base["mode"] = raw["mode"]
    try:
        br = int(raw.get("vertical_bitrate", 4500))
        base["vertical_bitrate"] = max(1000, min(15000, br))
    except (TypeError, ValueError):
        pass
    return base


class Config(dict):
    def __init__(self):
        super().__init__(copy.deepcopy(DEFAULTS))
        self.load()

    def load(self):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
            for k, v in data.items():
                if k == "destinations" and isinstance(v, list):
                    self["destinations"] = [_normalize_destination(d) for d in v if isinstance(d, dict)]
                elif k in DEFAULTS:
                    self[k] = v
            if not self.get("destinations"):
                self["destinations"] = default_destinations()
        except (OSError, ValueError):
            pass

    def save(self):
        try:
            tmp = CONFIG_FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(dict(self), f, indent=2, ensure_ascii=False)
            os.replace(tmp, CONFIG_FILE)
        except OSError:
            pass

    def reset(self):
        self.clear()
        self.update(copy.deepcopy(DEFAULTS))
