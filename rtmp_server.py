"""Servidor RTMP local (asyncio) para ingest do OBS Studio com fan-out FLV em tempo real.

Recebe 1 conexão RTMP do OBS (rtmp://127.0.0.1:1935/live) e replica o fluxo empacotado
em FLV para múltiplos assinantes independentes (workers FFmpeg), mantendo:
  - onMetaData
  - Video Sequence Header (AVC / Enhanced RTMP HEVC/AV1)
  - Audio Sequence Header (AAC)
  - Último GOP (a partir do keyframe mais recente)

Isso permite ligar/desligar qualquer destino no meio da live sem interromper o OBS
nem as demais plataformas.
"""
import asyncio
import queue
import struct
import threading
import time
from dataclasses import dataclass, field

FLV_HEADER = b"FLV\x01\x05\x00\x00\x00\x09\x00\x00\x00\x00"
MAX_GOP_BYTES = 20 * 1024 * 1024  # teto de segurança (20 MB)

VIDEO_CODEC_NAMES = {
    7: "H.264",
    12: "HEVC",
    1635135537: "AV1",
    1752589105: "HEVC",
    1635148593: "H.264",
}
AUDIO_CODEC_NAMES = {
    10: "AAC",
    2: "MP3",
    13: "Opus",
}


# --------------------------------------------------------------------------- AMF0 codec
def _amf0_decode_value(buf, pos):
    if pos >= len(buf):
        return None, pos
    marker = buf[pos]
    pos += 1
    if marker == 0x00:  # Number (IEEE 754 double BE)
        if pos + 8 > len(buf):
            return 0.0, len(buf)
        val = struct.unpack(">d", buf[pos:pos + 8])[0]
        return val, pos + 8
    if marker == 0x01:  # Boolean
        if pos >= len(buf):
            return False, len(buf)
        return bool(buf[pos]), pos + 1
    if marker == 0x02:  # String
        if pos + 2 > len(buf):
            return "", len(buf)
        n = struct.unpack(">H", buf[pos:pos + 2])[0]
        pos += 2
        return buf[pos:pos + n].decode("utf-8", "replace"), pos + n
    if marker == 0x03:  # Object
        obj = {}
        while pos + 3 <= len(buf):
            if buf[pos:pos + 3] == b"\x00\x00\x09":
                pos += 3
                break
            klen = struct.unpack(">H", buf[pos:pos + 2])[0]
            pos += 2
            key = buf[pos:pos + klen].decode("utf-8", "replace")
            pos += klen
            val, pos = _amf0_decode_value(buf, pos)
            obj[key] = val
        return obj, pos
    if marker in (0x05, 0x06):  # Null / Undefined
        return None, pos
    if marker == 0x08:  # ECMA Array
        pos += 4  # count
        obj = {}
        while pos + 3 <= len(buf):
            if buf[pos:pos + 3] == b"\x00\x00\x09":
                pos += 3
                break
            klen = struct.unpack(">H", buf[pos:pos + 2])[0]
            pos += 2
            key = buf[pos:pos + klen].decode("utf-8", "replace")
            pos += klen
            val, pos = _amf0_decode_value(buf, pos)
            obj[key] = val
        return obj, pos
    if marker == 0x0A:  # Strict Array
        if pos + 4 > len(buf):
            return [], len(buf)
        cnt = struct.unpack(">I", buf[pos:pos + 4])[0]
        pos += 4
        arr = []
        for _ in range(cnt):
            v, pos = _amf0_decode_value(buf, pos)
            arr.append(v)
        return arr, pos
    if marker == 0x0C:  # Long String
        if pos + 4 > len(buf):
            return "", len(buf)
        n = struct.unpack(">I", buf[pos:pos + 4])[0]
        pos += 4
        return buf[pos:pos + n].decode("utf-8", "replace"), pos + n
    return None, len(buf)


def amf0_decode(buf):
    vals = []
    pos = 0
    while pos < len(buf):
        v, new_pos = _amf0_decode_value(buf, pos)
        vals.append(v)
        if new_pos <= pos:
            break
        pos = new_pos
    return vals


def amf0_encode(val):
    if val is None:
        return b"\x05"
    if isinstance(val, bool):
        return b"\x01" + (b"\x01" if val else b"\x00")
    if isinstance(val, (int, float)):
        return b"\x00" + struct.pack(">d", float(val))
    if isinstance(val, str):
        raw = val.encode("utf-8")
        return b"\x02" + struct.pack(">H", len(raw)) + raw
    if isinstance(val, dict):
        out = bytearray(b"\x03")
        for k, v in val.items():
            kb = str(k).encode("utf-8")
            out += struct.pack(">H", len(kb)) + kb + amf0_encode(v)
        out += b"\x00\x00\x09"
        return bytes(out)
    return b"\x05"


def pack_flv_tag(tag_type, timestamp_ms, payload):
    """Empacota uma tag FLV completa (11 bytes header + payload + 4 bytes PreviousTagSize)."""
    ts = max(0, int(timestamp_ms))
    data_size = len(payload)
    header = bytes([
        tag_type & 0xFF,
        (data_size >> 16) & 0xFF,
        (data_size >> 8) & 0xFF,
        data_size & 0xFF,
        (ts >> 16) & 0xFF,
        (ts >> 8) & 0xFF,
        ts & 0xFF,
        (ts >> 24) & 0xFF,
        0, 0, 0,  # StreamID = 0
    ])
    prev_size = struct.pack(">I", 11 + data_size)
    return header + payload + prev_size


def _classify_video(payload):
    """Retorna (is_seq_header, is_keyframe)."""
    if len(payload) < 2:
        return False, False
    b0 = payload[0]
    if b0 & 0x80:  # Enhanced RTMP (HEVC, AV1, etc.)
        frame_type = (b0 >> 4) & 0x07
        pkt_type = b0 & 0x0F
        return (pkt_type == 0), (frame_type == 1)
    frame_type = (b0 >> 4) & 0x0F
    codec_id = b0 & 0x0F
    is_key = frame_type == 1
    is_seq = (codec_id in (7, 12)) and payload[1] == 0
    return is_seq, is_key


def _classify_audio(payload):
    """Retorna is_seq_header para AAC."""
    if len(payload) < 2:
        return False
    sound_fmt = (payload[0] >> 4) & 0x0F
    return sound_fmt == 10 and payload[1] == 0


# --------------------------------------------------------------------------- Estado & Assinantes
@dataclass
class IngestStats:
    server_running: bool = False
    live: bool = False
    stream_key: str = ""
    bitrate_kbps: float = 0.0
    fps: float = 0.0
    width: int = 0
    height: int = 0
    video_codec: str = ""
    audio_codec: str = ""
    uptime_sec: float = 0.0
    error: str = ""


class FlvSubscriber:
    """Fila thread-safe de blocos FLV para um worker FFmpeg."""

    def __init__(self, sub_id, max_chunks=400):
        self.sub_id = sub_id
        self.q = queue.Queue(maxsize=max_chunks)
        self.base_ts = None
        self.closed = False
        self.dropped = 0

    def push_raw(self, data):
        if self.closed:
            return
        try:
            self.q.put_nowait(data)
        except queue.Full:
            # Descarta o pacote mais antigo para evitar travar o servidor RTMP
            try:
                self.q.get_nowait()
                self.q.put_nowait(data)
                self.dropped += 1
            except queue.Empty:
                pass

    def push_tag(self, tag_type, ts_ms, payload):
        if self.closed:
            return
        if self.base_ts is None:
            self.base_ts = ts_ms
        rel_ts = max(0, ts_ms - self.base_ts)
        self.push_raw(pack_flv_tag(tag_type, rel_ts, payload))

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.q.put_nowait(None)
        except queue.Full:
            try:
                self.q.get_nowait()
            except queue.Empty:
                pass
            try:
                self.q.put_nowait(None)
            except queue.Full:
                pass


# --------------------------------------------------------------------------- Sessão RTMP
@dataclass
class _ChunkState:
    timestamp: int = 0
    timestamp_delta: int = 0
    msg_len: int = 0
    msg_type: int = 0
    msg_stream_id: int = 0
    buf: bytearray = field(default_factory=bytearray)


class RTMPServer:
    """Servidor RTMP local rodando em thread própria com event loop asyncio."""

    def __init__(self, on_log=None, on_ingest_state=None):
        self._on_log = on_log
        self._on_ingest_state = on_ingest_state
        self.host = "127.0.0.1"
        self.port = 1935
        self.app_name = "live"
        self.expected_key = "lstream"
        self.accept_any_key = True

        self._lock = threading.Lock()
        self._subscribers = {}  # sub_id -> FlvSubscriber
        self._metadata_payload = None
        self._video_seq = None
        self._audio_seq = None
        self._gop = []  # lista de (tag_type, ts_ms, payload) começando no keyframe mais recente
        self._gop_bytes = 0

        self._stats = IngestStats()
        self._active_writer = None
        self._live_since = 0.0
        self._win_bytes = 0
        self._win_frames = 0
        self._win_time = time.monotonic()

        self._thread = None
        self._loop = None
        self._server = None
        self._stop_evt = None

    def _log(self, msg):
        if self._on_log:
            self._on_log("server", msg)

    def _emit_state(self, live):
        if self._on_ingest_state:
            self._on_ingest_state(live)

    def stats(self):
        with self._lock:
            st = IngestStats(**self._stats.__dict__)
            if st.live and self._live_since > 0:
                st.uptime_sec = max(0.0, time.monotonic() - self._live_since)
            return st

    def is_running(self):
        with self._lock:
            return self._stats.server_running

    def is_live(self):
        with self._lock:
            return self._stats.live

    def configure(self, host="127.0.0.1", port=1935, app_name="live", expected_key="lstream", accept_any_key=True):
        self.host = host or "127.0.0.1"
        self.port = int(port or 1935)
        self.app_name = (app_name or "live").strip("/")
        self.expected_key = expected_key or ""
        self.accept_any_key = bool(accept_any_key)

    def start(self):
        if self._thread and self._thread.is_alive():
            return True
        started = threading.Event()
        err_box = [None]

        def runner():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            self._loop = loop
            self._stop_evt = asyncio.Event()

            async def serve():
                try:
                    self._server = await asyncio.start_server(self._handle_client, self.host, self.port)
                except OSError as e:
                    err_box[0] = str(e)
                    with self._lock:
                        self._stats.server_running = False
                        self._stats.error = str(e)
                    started.set()
                    return
                with self._lock:
                    self._stats.server_running = True
                    self._stats.error = ""
                self._log(f"RTMP server listening on rtmp://{self.host}:{self.port}/{self.app_name}")
                started.set()
                await self._stop_evt.wait()
                self._server.close()
                await self._server.wait_closed()
                with self._lock:
                    self._stats.server_running = False
                    self._stats.live = False

            try:
                loop.run_until_complete(serve())
            finally:
                # Encerra quaisquer assinantes pendentes
                with self._lock:
                    for sub in list(self._subscribers.values()):
                        sub.close()
                    self._subscribers.clear()
                loop.close()
                self._loop = None

        self._thread = threading.Thread(target=runner, name="LStream-RTMP", daemon=True)
        self._thread.start()
        started.wait(timeout=3.0)
        if err_box[0]:
            self._log(f"Failed to start RTMP server: {err_box[0]}")
            return False
        return True

    def stop(self):
        loop = self._loop
        if loop and self._stop_evt:
            def _trigger():
                if self._active_writer is not None:
                    try:
                        self._active_writer.close()
                    except Exception:  # noqa: BLE001
                        pass
                self._stop_evt.set()

            try:
                loop.call_soon_threadsafe(_trigger)
            except RuntimeError:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=3.0)
        self._thread = None
        with self._lock:
            self._stats.server_running = False
            self._stats.live = False
            self._clear_cache_locked()

    def subscribe(self, sub_id):
        """Registra um assinante e já injeta cabeçalho FLV + metadata + sequence headers + último GOP."""
        sub = FlvSubscriber(sub_id)
        with self._lock:
            sub.push_raw(FLV_HEADER)
            if self._metadata_payload:
                sub.push_raw(pack_flv_tag(18, 0, self._metadata_payload))
            if self._video_seq:
                sub.push_raw(pack_flv_tag(9, 0, self._video_seq))
            if self._audio_seq:
                sub.push_raw(pack_flv_tag(8, 0, self._audio_seq))
            if self._gop:
                sub.base_ts = self._gop[0][1]
                for tag_type, ts_ms, payload in self._gop:
                    sub.push_tag(tag_type, ts_ms, payload)
            self._subscribers[sub_id] = sub
        return sub

    def unsubscribe(self, sub_id):
        with self._lock:
            sub = self._subscribers.pop(sub_id, None)
        if sub:
            sub.close()

    def _clear_cache_locked(self):
        self._metadata_payload = None
        self._video_seq = None
        self._audio_seq = None
        self._gop.clear()
        self._gop_bytes = 0

    def _on_media_packet(self, msg_type, ts_ms, payload):
        now = time.monotonic()
        with self._lock:
            self._win_bytes += len(payload)
            if msg_type == 9:
                self._win_frames += 1
            dt = now - self._win_time
            if dt >= 1.0:
                self._stats.bitrate_kbps = (self._win_bytes * 8.0) / (dt * 1000.0)
                self._stats.fps = self._win_frames / dt
                self._win_bytes = 0
                self._win_frames = 0
                self._win_time = now

            if msg_type == 18:  # Script Data / onMetaData
                vals = amf0_decode(payload)
                meta = None
                if vals and vals[0] == "@setDataFrame" and len(vals) >= 3:
                    # OBS envia ["@setDataFrame", "onMetaData", {...}] — no FLV removemos "@setDataFrame"
                    clean = amf0_encode("onMetaData") + amf0_encode(vals[2])
                    self._metadata_payload = clean
                    meta = vals[2] if isinstance(vals[2], dict) else None
                    payload_to_send = clean
                else:
                    self._metadata_payload = payload
                    if len(vals) >= 2 and isinstance(vals[1], dict):
                        meta = vals[1]
                    payload_to_send = payload
                if meta:
                    self._stats.width = int(meta.get("width") or self._stats.width or 0)
                    self._stats.height = int(meta.get("height") or self._stats.height or 0)
                    vc = meta.get("videocodecid")
                    ac = meta.get("audiocodecid")
                    if vc is not None:
                        self._stats.video_codec = VIDEO_CODEC_NAMES.get(int(vc), str(vc)) if isinstance(vc, (int, float)) else str(vc)
                    if ac is not None:
                        self._stats.audio_codec = AUDIO_CODEC_NAMES.get(int(ac), str(ac)) if isinstance(ac, (int, float)) else str(ac)
                for sub in list(self._subscribers.values()):
                    sub.push_raw(pack_flv_tag(18, 0, payload_to_send))
                return

            if msg_type == 9:  # Video
                is_seq, is_key = _classify_video(payload)
                if is_seq:
                    self._video_seq = payload
                    for sub in list(self._subscribers.values()):
                        sub.push_raw(pack_flv_tag(9, 0, payload))
                    return
                if is_key:
                    self._gop.clear()
                    self._gop_bytes = 0
                if self._gop_bytes + len(payload) <= MAX_GOP_BYTES:
                    self._gop.append((9, ts_ms, payload))
                    self._gop_bytes += len(payload)
                for sub in list(self._subscribers.values()):
                    sub.push_tag(9, ts_ms, payload)
                return

            if msg_type == 8:  # Audio
                if _classify_audio(payload):
                    self._audio_seq = payload
                    for sub in list(self._subscribers.values()):
                        sub.push_raw(pack_flv_tag(8, 0, payload))
                    return
                if self._gop and (self._gop_bytes + len(payload) <= MAX_GOP_BYTES):
                    self._gop.append((8, ts_ms, payload))
                    self._gop_bytes += len(payload)
                for sub in list(self._subscribers.values()):
                    sub.push_tag(8, ts_ms, payload)

    # ------------------------------------------------------------------ RTMP wire protocol
    async def _send_rtmp_message(self, writer, csid, msg_type, stream_id, payload, chunk_size=4096):
        msg_len = len(payload)
        # fmt=0 header (12 bytes for csid < 64)
        hdr0 = bytes([
            csid & 0x3F,
            0, 0, 0,  # timestamp
            (msg_len >> 16) & 0xFF, (msg_len >> 8) & 0xFF, msg_len & 0xFF,
            msg_type & 0xFF,
        ]) + struct.pack("<I", stream_id)
        offset = 0
        first = True
        while offset < msg_len or first:
            end = min(msg_len, offset + chunk_size)
            if first:
                writer.write(hdr0 + payload[offset:end])
                first = False
            else:
                writer.write(bytes([0xC0 | (csid & 0x3F)]) + payload[offset:end])
            offset = end
        await writer.drain()

    async def _handle_client(self, reader, writer):
        peer = writer.get_extra_info("peername")
        self._log(f"Incoming RTMP connection from {peer}")
        in_chunk_size = 128
        out_chunk_size = 4096
        chunks = {}
        publishing = False
        bytes_in = 0
        ack_window = 2_500_000
        next_ack = ack_window

        try:
            # --- RTMP Handshake (C0 + C1 -> S0 + S1 + S2 -> C2)
            c0 = await reader.readexactly(1)
            if c0[0] != 3:
                self._log(f"Unsupported RTMP version: {c0[0]}")
                return
            c1 = await reader.readexactly(1536)
            s1 = struct.pack(">II", int(time.time()) & 0xFFFFFFFF, 0) + (b"\x00" * 1528)
            writer.write(b"\x03" + s1 + c1)
            await writer.drain()
            await reader.readexactly(1536)  # C2

            while True:
                b0_raw = await reader.readexactly(1)
                bytes_in += 1
                b0 = b0_raw[0]
                fmt = (b0 >> 6) & 0x03
                csid = b0 & 0x3F
                if csid == 0:
                    csid = (await reader.readexactly(1))[0] + 64
                    bytes_in += 1
                elif csid == 1:
                    ext = await reader.readexactly(2)
                    bytes_in += 2
                    csid = ext[0] + (ext[1] << 8) + 64

                st = chunks.get(csid)
                if st is None:
                    st = _ChunkState()
                    chunks[csid] = st

                ts_field = 0
                if fmt == 0:
                    hdr = await reader.readexactly(11)
                    bytes_in += 11
                    ts_field = (hdr[0] << 16) | (hdr[1] << 8) | hdr[2]
                    st.msg_len = (hdr[3] << 16) | (hdr[4] << 8) | hdr[5]
                    st.msg_type = hdr[6]
                    st.msg_stream_id = struct.unpack("<I", hdr[7:11])[0]
                    st.timestamp_delta = 0
                elif fmt == 1:
                    hdr = await reader.readexactly(7)
                    bytes_in += 7
                    ts_field = (hdr[0] << 16) | (hdr[1] << 8) | hdr[2]
                    st.msg_len = (hdr[3] << 16) | (hdr[4] << 8) | hdr[5]
                    st.msg_type = hdr[6]
                    st.timestamp_delta = ts_field
                elif fmt == 2:
                    hdr = await reader.readexactly(3)
                    bytes_in += 3
                    ts_field = (hdr[0] << 16) | (hdr[1] << 8) | hdr[2]
                    st.timestamp_delta = ts_field

                if fmt in (0, 1, 2):
                    if ts_field == 0xFFFFFF:
                        ext_ts = struct.unpack(">I", await reader.readexactly(4))[0]
                        bytes_in += 4
                        if fmt == 0:
                            st.timestamp = ext_ts
                        else:
                            st.timestamp_delta = ext_ts
                            st.timestamp += ext_ts
                    else:
                        if fmt == 0:
                            st.timestamp = ts_field
                        else:
                            st.timestamp += ts_field
                elif fmt == 3 and len(st.buf) == 0:
                    # Novo pacote com fmt=3 reutiliza o último delta
                    if st.timestamp_delta == 0xFFFFFF:
                        ext_ts = struct.unpack(">I", await reader.readexactly(4))[0]
                        bytes_in += 4
                        st.timestamp += ext_ts
                    else:
                        st.timestamp += st.timestamp_delta

                remaining = st.msg_len - len(st.buf)
                to_read = min(in_chunk_size, remaining) if remaining > 0 else 0
                if to_read > 0:
                    chunk = await reader.readexactly(to_read)
                    bytes_in += len(chunk)
                    st.buf.extend(chunk)

                if bytes_in >= next_ack:
                    await self._send_rtmp_message(writer, 2, 3, 0, struct.pack(">I", bytes_in & 0xFFFFFFFF), out_chunk_size)
                    next_ack = bytes_in + ack_window

                if len(st.buf) < st.msg_len:
                    continue

                payload = bytes(st.buf)
                st.buf.clear()
                mtype = st.msg_type

                if mtype == 1:  # Set Chunk Size
                    if len(payload) >= 4:
                        in_chunk_size = max(1, struct.unpack(">I", payload[:4])[0] & 0x7FFFFFFF)
                elif mtype == 5:  # Window Ack Size
                    if len(payload) >= 4:
                        ack_window = max(65536, struct.unpack(">I", payload[:4])[0])
                elif mtype in (8, 9, 18):  # Audio, Video, Data (AMF0)
                    if publishing:
                        self._on_media_packet(mtype, st.timestamp, payload)
                elif mtype == 20:  # Command Message (AMF0)
                    vals = amf0_decode(payload)
                    if not vals:
                        continue
                    cmd = vals[0]
                    txid = vals[1] if len(vals) > 1 else 0

                    if cmd == "connect":
                        # Window Ack Size, Set Peer Bandwidth, Stream Begin, Set Chunk Size
                        await self._send_rtmp_message(writer, 2, 5, 0, struct.pack(">I", 2_500_000), out_chunk_size)
                        await self._send_rtmp_message(writer, 2, 6, 0, struct.pack(">IB", 2_500_000, 2), out_chunk_size)
                        await self._send_rtmp_message(writer, 2, 4, 0, struct.pack(">HI", 0, 0), out_chunk_size)
                        await self._send_rtmp_message(writer, 2, 1, 0, struct.pack(">I", out_chunk_size), out_chunk_size)
                        resp = (
                            amf0_encode("_result")
                            + amf0_encode(txid)
                            + amf0_encode({"fmsVer": "FMS/3,0,1,123", "capabilities": 31.0})
                            + amf0_encode({
                                "level": "status",
                                "code": "NetConnection.Connect.Success",
                                "description": "Connection succeeded.",
                                "objectEncoding": 0.0,
                            })
                        )
                        await self._send_rtmp_message(writer, 3, 20, 0, resp, out_chunk_size)

                    elif cmd == "releaseStream":
                        resp = amf0_encode("_result") + amf0_encode(txid) + amf0_encode(None) + amf0_encode(None)
                        await self._send_rtmp_message(writer, 3, 20, 0, resp, out_chunk_size)

                    elif cmd == "FCPublish":
                        key = str(vals[3]) if len(vals) > 3 else ""
                        resp = amf0_encode("_result") + amf0_encode(txid) + amf0_encode(None) + amf0_encode(None)
                        await self._send_rtmp_message(writer, 3, 20, 0, resp, out_chunk_size)
                        note = amf0_encode("onFCPublish") + amf0_encode(0) + amf0_encode(None) + amf0_encode({
                            "code": "NetStream.Publish.Start",
                            "description": key,
                        })
                        await self._send_rtmp_message(writer, 3, 20, 0, note, out_chunk_size)

                    elif cmd == "createStream":
                        resp = amf0_encode("_result") + amf0_encode(txid) + amf0_encode(None) + amf0_encode(1.0)
                        await self._send_rtmp_message(writer, 3, 20, 0, resp, out_chunk_size)

                    elif cmd == "publish":
                        key = str(vals[3]).split("?")[0] if len(vals) > 3 else ""
                        if not self.accept_any_key and self.expected_key and key != self.expected_key:
                            self._log("OBS rejected: invalid stream key")
                            err_msg = amf0_encode("onStatus") + amf0_encode(0) + amf0_encode(None) + amf0_encode({
                                "level": "error",
                                "code": "NetStream.Publish.BadName",
                                "description": "Invalid stream key.",
                            })
                            await self._send_rtmp_message(writer, 5, 20, 1, err_msg, out_chunk_size)
                            return

                        # Fecha publisher anterior, se houver
                        if self._active_writer is not None and self._active_writer is not writer:
                            try:
                                self._active_writer.close()
                            except Exception:  # noqa: BLE001
                                pass
                        self._active_writer = writer
                        publishing = True
                        with self._lock:
                            self._clear_cache_locked()
                            self._stats.live = True
                            self._stats.stream_key = key
                            self._stats.bitrate_kbps = 0.0
                            self._stats.fps = 0.0
                            self._stats.width = 0
                            self._stats.height = 0
                            self._stats.video_codec = ""
                            self._stats.audio_codec = ""
                            self._live_since = time.monotonic()
                            self._win_bytes = 0
                            self._win_frames = 0
                            self._win_time = time.monotonic()
                        self._log("OBS started streaming to local RTMP ingest")
                        ok_msg = amf0_encode("onStatus") + amf0_encode(0) + amf0_encode(None) + amf0_encode({
                            "level": "status",
                            "code": "NetStream.Publish.Start",
                            "description": "Start publishing",
                        })
                        await self._send_rtmp_message(writer, 5, 20, 1, ok_msg, out_chunk_size)
                        self._emit_state(True)

                    elif cmd in ("FCUnpublish", "deleteStream"):
                        break

        except (asyncio.IncompleteReadError, ConnectionResetError, BrokenPipeError, OSError):
            pass
        except Exception as e:  # noqa: BLE001
            self._log(f"RTMP session error: {e}")
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:  # noqa: BLE001
                pass
            if publishing and self._active_writer is writer:
                self._active_writer = None
                with self._lock:
                    self._stats.live = False
                    self._stats.bitrate_kbps = 0.0
                    self._stats.fps = 0.0
                    self._stats.uptime_sec = 0.0
                    self._clear_cache_locked()
                self._log("OBS disconnected from local RTMP ingest")
                self._emit_state(False)
