"""Teste end-to-end do RTMPServer + fan-out FLV + FFmpeg relay (2 destinos simultâneos)."""
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import Config, make_destination
from relay import MultistreamEngine, build_rtmp_target, find_ffmpeg, mask_secret, probe_ffmpeg
from rtmp_server import RTMPServer, amf0_decode, amf0_encode


def _free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_amf0_roundtrip():
    raw = amf0_encode("connect") + amf0_encode(1.0) + amf0_encode({"app": "live", "ok": True})
    vals = amf0_decode(raw)
    assert vals[0] == "connect"
    assert vals[1] == 1.0
    assert vals[2]["app"] == "live"
    assert vals[2]["ok"] is True


def test_url_and_masking():
    assert build_rtmp_target("rtmp://live.twitch.tv/app", "live_secret_123") == "rtmp://live.twitch.tv/app/live_secret_123"
    assert build_rtmp_target("rtmp://live.twitch.tv/app/", "live_secret_123") == "rtmp://live.twitch.tv/app/live_secret_123"
    assert "live_secret_123" not in mask_secret("error pushing to live_secret_123", "live_secret_123")


def test_rtmp_ingest_and_fanout_with_ffmpeg():
    ffmpeg = find_ffmpeg()
    assert ffmpeg, "FFmpeg precisa estar instalado para o teste end-to-end"
    ver, encs = probe_ffmpeg(ffmpeg)
    assert ver, "Versão do FFmpeg não detectada"

    ingest_port = _free_port()
    dest1_port = _free_port()
    dest2_port = _free_port()

    # Dois servidores RTMP receptores simulando 2 plataformas (ex.: Twitch e YouTube)
    sink1 = RTMPServer()
    sink1.configure("127.0.0.1", dest1_port, "app", "", True)
    sink2 = RTMPServer()
    sink2.configure("127.0.0.1", dest2_port, "live2", "", True)
    assert sink1.start() and sink2.start()

    cfg = Config()
    cfg["rtmp_port"] = ingest_port
    cfg["rtmp_app"] = "live"
    cfg["accept_any_key"] = True
    cfg["destinations"] = [
        make_destination("twitch", "Sink1", url=f"rtmp://127.0.0.1:{dest1_port}/app", key="k1", enabled=True, dest_id="s1"),
        make_destination("youtube", "Sink2", url=f"rtmp://127.0.0.1:{dest2_port}/live2", key="k2", enabled=True, dest_id="s2"),
    ]

    engine = MultistreamEngine(cfg)
    assert engine.start_server()

    # Simula OBS enviando H.264 + AAC para o servidor RTMP local por 4 segundos
    pub_cmd = [
        ffmpeg, "-hide_banner", "-loglevel", "error",
        "-re",
        "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=30",
        "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=44100",
        "-t", "4",
        "-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-g", "30", "-b:v", "800k",
        "-c:a", "aac", "-b:a", "96k",
        "-f", "flv", f"rtmp://127.0.0.1:{ingest_port}/live/lstream",
    ]
    pub = subprocess.Popen(pub_cmd)
    try:
        deadline = time.monotonic() + 6.0
        saw_live_both = False
        while time.monotonic() < deadline:
            if engine.server.is_live() and sink1.is_live() and sink2.is_live():
                saw_live_both = True
                break
            time.sleep(0.2)
        assert saw_live_both, f"Esperava ambos destinos ao vivo: ingest={engine.server.is_live()} s1={sink1.is_live()} s2={sink2.is_live()}"
        pub.wait(timeout=8.0)
        assert pub.returncode == 0
    finally:
        if pub.poll() is None:
            pub.terminate()
        engine.shutdown()
        sink1.stop()
        sink2.stop()


if __name__ == "__main__":
    test_amf0_roundtrip()
    print("[OK] test_amf0_roundtrip")
    test_url_and_masking()
    print("[OK] test_url_and_masking")
    test_rtmp_ingest_and_fanout_with_ffmpeg()
    print("[OK] test_rtmp_ingest_and_fanout_with_ffmpeg (OBS -> LStream -> 2 destinos simultâneos!)")
