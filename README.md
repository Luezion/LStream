# LStream

Aplicativo desktop de **Multistream** para Windows (irmão do **LChat** e **LLyrics**), feito em **Python + PySide6 + FFmpeg**.

Transmita uma única vez do **OBS Studio** para o LStream e retransmita simultaneamente para **Twitch, YouTube, Kick, TikTok e destinos RTMP/RTMPS personalizados** sem peso extra na GPU (`-c copy`).

## Como usar
1. Abra o **LStream** (o servidor RTMP local inicia automaticamente em `rtmp://127.0.0.1:1935/live`).
2. No **OBS Studio**: `Configurações → Transmissão → Serviço: Personalizado…`
   - **Servidor:** `rtmp://127.0.0.1:1935/live`
   - **Chave de transmissão:** `lstream`
3. No **LStream**, cole a URL e Stream Key de cada plataforma desejada e ative o interruptor do card.
4. Inicie a transmissão no OBS! Você pode ligar ou desligar qualquer destino no meio da live sem interromper as outras plataformas.

## Rodar pelo código-fonte
Requer Python 3.11+ e `ffmpeg` no `PATH` (ou selecionado em **Ajustes → Motor FFmpeg**):
```powershell
python -m pip install -r requirements.txt
python main.py
```
