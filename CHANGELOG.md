# Changelog

## 1.0.0

### Português
- Lançamento inicial do **LStream** (irmão do LChat e LLyrics).
- Servidor RTMP local embutido (`rtmp://127.0.0.1:1935/live`) para receber o sinal do OBS Studio.
- Retransmissão simultânea via FFmpeg (`-c copy`, 0% peso extra na GPU) para **Twitch, YouTube, Kick, TikTok e destinos RTMP/RTMPS personalizados**.
- Ligar e desligar destinos individualmente no meio da live sem derrubar as demais plataformas.
- Reconexão automática isolada por destino, métricas em tempo real (bitrate, FPS, uptime) e logs filtráveis.
- Modo opcional **Vertical 9:16** (1080x1920) com detecção automática de NVENC / AMF / QSV / x264.
- Tema escuro e claro suave, 3 idiomas (EN / ES / PT-BR) e atualização automática via GitHub Releases.

### English
- Initial release of **LStream** (sibling app to LChat and LLyrics).
- Built-in local RTMP ingest server (`rtmp://127.0.0.1:1935/live`) for OBS Studio.
- Simultaneous FFmpeg relay (`-c copy`, zero extra GPU load) to **Twitch, YouTube, Kick, TikTok and custom RTMP/RTMPS destinations**.
- Toggle individual destinations live without interrupting OBS or other platforms.
- Per-destination auto-reconnect, live telemetry (bitrate, FPS, uptime), and filterable logs.
- Optional **Vertical 9:16** mode (1080x1920) with NVENC / AMF / QSV / x264 support.
- Dark and light themes, 3 languages (EN / ES / PT-BR), and native GitHub Releases auto-updater.
