"""Traduções do LStream em 3 idiomas: English (en), Español (es), Português (pt)."""

LANGS = [
    ("en", "English"),
    ("es", "Español"),
    ("pt", "Português"),
]

_lang = "pt"


def set_lang(code):
    global _lang
    _lang = code if code in ("en", "es", "pt") else "en"


def lang():
    return _lang


S = {
    # Janela e navegação
    "app.title": ("LStream — Multistream", "LStream — Multistream", "LStream — Multistream"),
    "nav.destinations": ("Destinations", "Destinos", "Destinos"),
    "nav.ingest": ("OBS / Ingest", "OBS / Ingest", "OBS / Ingest"),
    "nav.logs": ("Logs", "Registros", "Logs"),
    "nav.settings": ("Settings", "Ajustes", "Ajustes"),

    # Status geral / topbar
    "server.start": ("Start Server", "Iniciar servidor", "Iniciar servidor"),
    "server.stop": ("Stop Server", "Detener servidor", "Parar servidor"),
    "server.stopped": ("Server stopped", "Servidor detenido", "Servidor parado"),
    "server.listening": ("Waiting for OBS", "Esperando OBS", "Aguardando OBS"),
    "server.live": ("OBS Live · {n} active", "OBS En vivo · {n} activos", "OBS Ao vivo · {n} ativos"),
    "server.error": ("Server error", "Error del servidor", "Erro no servidor"),

    # Destinos
    "dest.title": ("Multistream Destinations", "Destinos de Multistream", "Destinos de Multistream"),
    "dest.sub": (
        "Stream once from OBS to LStream and relay to all platforms simultaneously with zero extra GPU load.",
        "Transmite una sola vez desde OBS a LStream y retransmite a todas las plataformas sin carga extra de GPU.",
        "Transmita uma única vez do OBS para o LStream e retransmita para todas as plataformas sem peso extra na GPU.",
    ),
    "dest.enable_all": ("Enable all", "Activar todos", "Ligar todos"),
    "dest.disable_all": ("Disable all", "Desactivar todos", "Desligar todos"),
    "dest.add_custom": ("+ Add RTMP destination", "+ Añadir destino RTMP", "+ Adicionar destino RTMP"),
    "dest.url": ("Server URL", "URL del servidor", "URL do servidor"),
    "dest.key": ("Stream Key", "Clave de transmisión", "Chave de transmissão"),
    "dest.key_placeholder": ("Paste your stream key...", "Pega tu clave de transmisión...", "Cole sua chave de transmissão..."),
    "dest.name_placeholder": ("Destination name", "Nombre del destino", "Nome do destino"),
    "dest.mode": ("Relay mode", "Modo de retransmisión", "Modo de envio"),
    "dest.show_key": ("Show", "Ver", "Ver"),
    "dest.hide_key": ("Hide", "Ocultar", "Ocultar"),
    "dest.remove": ("Remove", "Eliminar", "Remover"),
    "dest.missing_creds": ("Fill URL & Stream Key", "Completa URL y clave", "Preencha URL e Chave"),
    "dest.ffmpeg_missing": ("FFmpeg not found", "FFmpeg no encontrado", "FFmpeg não encontrado"),
    "dest.vbitrate": ("Vertical bitrate (kbps)", "Bitrate vertical (kbps)", "Bitrate vertical (kbps)"),
    "dest.tiktok_note": (
        "TikTok generates a new Server URL & Key per session (Go LIVE → Stream Key). If your account only has TikTok LIVE Studio, use OBS Virtual Camera.",
        "TikTok genera una nueva URL y clave por sesión (Go LIVE → Clave). Si tu cuenta solo tiene TikTok LIVE Studio, usa la Cámara Virtual de OBS.",
        "O TikTok gera uma nova URL e chave por live (Go LIVE → Chave de transmissão). Se sua conta só tiver TikTok LIVE Studio, use a Câmera Virtual do OBS.",
    ),

    # Status de destino
    "st.stopped": ("Stopped", "Detenido", "Parado"),
    "st.waiting": ("Waiting for OBS", "Esperando OBS", "Aguardando OBS"),
    "st.connecting": ("Connecting...", "Conectando...", "Conectando..."),
    "st.live": ("Live", "En vivo", "Ao vivo"),
    "st.reconnecting": ("Reconnecting...", "Reconectando...", "Reconectando..."),
    "st.error": ("Error", "Error", "Erro"),

    # Modos e encoders
    "mode.copy": ("Copy (0% GPU)", "Copiar (0% GPU)", "Copiar (0% GPU)"),
    "mode.vertical": ("Vertical 9:16", "Vertical 9:16", "Vertical 9:16"),
    "enc.auto": ("Auto (GPU if available)", "Auto (GPU si disponible)", "Automático (GPU se disponível)"),

    # Resumo de ingest
    "ingest.badge_idle": ("OBS disconnected", "OBS desconectado", "OBS desconectado"),
    "ingest.badge_live": ("OBS connected", "OBS conectado", "OBS conectado"),
    "ingest.title": ("OBS Studio Setup", "Configuración de OBS Studio", "Configurar no OBS Studio"),
    "ingest.sub": (
        "Point your OBS stream output to the local server below. LStream splits the signal to every enabled platform.",
        "Apunta la salida de transmisión de OBS al servidor local. LStream divide la señal a cada plataforma activa.",
        "Aponte a saída de transmissão do OBS para o servidor local abaixo. O LStream divide o sinal para cada plataforma ativa.",
    ),
    "ingest.card_obs": ("1. Connect OBS to LStream", "1. Conectar OBS a LStream", "1. Conectar o OBS ao LStream"),
    "ingest.card_obs_sub": (
        "In OBS: Settings → Stream → Service: Custom…",
        "En OBS: Ajustes → Emisión → Servicio: Personalizado…",
        "No OBS: Configurações → Transmissão → Serviço: Personalizado…",
    ),
    "ingest.server_url": ("Server", "Servidor", "Servidor"),
    "ingest.stream_key": ("Stream Key", "Clave de transmisión", "Chave de transmissão"),
    "ingest.copy": ("Copy", "Copiar", "Copiar"),
    "ingest.copied": ("Copied!", "¡Copiado!", "Copiado!"),
    "ingest.card_local": ("2. Local RTMP Server", "2. Servidor RTMP local", "2. Servidor RTMP local"),
    "ingest.port": ("Port", "Puerto", "Porta"),
    "ingest.app": ("Application path", "Ruta de aplicación", "Caminho (app)"),
    "ingest.any_key": ("Accept any stream key from OBS", "Aceptar cualquier clave desde OBS", "Aceitar qualquer chave do OBS"),
    "ingest.auto_start": ("Start RTMP server automatically on launch", "Iniciar servidor RTMP al abrir", "Iniciar servidor RTMP ao abrir o app"),
    "ingest.auto_relay": ("Start enabled destinations when OBS goes live", "Iniciar destinos activos cuando OBS transmita", "Iniciar destinos ligados quando o OBS transmitir"),
    "ingest.apply_restart": ("Apply & restart server", "Aplicar y reiniciar servidor", "Aplicar e reiniciar servidor"),
    "ingest.card_diag": ("Live Input Signal", "Señal de entrada en vivo", "Sinal de entrada ao vivo"),
    "ingest.waiting_signal": (
        "Start streaming in OBS to see live bitrate, resolution, FPS and codec.",
        "Inicia la transmisión en OBS para ver bitrate, resolución, FPS y códec.",
        "Inicie a transmissão no OBS para ver bitrate, resolução, FPS e codec em tempo real.",
    ),
    "ingest.stat_status": ("Status", "Estado", "Status"),
    "ingest.stat_bitrate": ("Input Bitrate", "Bitrate de entrada", "Bitrate de entrada"),
    "ingest.stat_video": ("Video", "Video", "Vídeo"),
    "ingest.stat_uptime": ("Uptime", "Tiempo en vivo", "Tempo ao vivo"),

    # Logs
    "logs.title": ("Activity & Relay Logs", "Registros de actividad", "Logs de atividade e relay"),
    "logs.sub": (
        "Inspect RTMP server events and FFmpeg output for each platform.",
        "Inspecciona eventos del servidor RTMP y salida de FFmpeg por plataforma.",
        "Acompanhe eventos do servidor RTMP e a saída do FFmpeg de cada plataforma.",
    ),
    "logs.filter_all": ("All sources", "Todas las fuentes", "Todas as origens"),
    "logs.copy": ("Copy logs", "Copiar registros", "Copiar logs"),
    "logs.clear": ("Clear", "Limpiar", "Limpar"),

    # Ajustes
    "set.title": ("Settings", "Ajustes", "Ajustes"),
    "set.sub": (
        "Configure language, FFmpeg engine, reconnection and updates.",
        "Configura idioma, motor FFmpeg, reconexión y actualizaciones.",
        "Configure idioma, motor FFmpeg, reconexão automática e atualizações.",
    ),
    "set.card_general": ("General", "General", "Geral"),
    "set.language": ("Language", "Idioma", "Idioma"),
    "set.minimize_tray": ("Minimize to system tray when closing", "Minimizar a la bandeja al cerrar", "Minimizar para a bandeja ao fechar"),
    "set.autostart": ("Start with Windows", "Iniciar con Windows", "Iniciar com o Windows"),
    "set.card_engine": ("FFmpeg Relay Engine", "Motor FFmpeg", "Motor FFmpeg"),
    "set.ffmpeg_status": ("Detected FFmpeg", "FFmpeg detectado", "FFmpeg detectado"),
    "set.ffmpeg_ok": ("Ready · {ver}", "Listo · {ver}", "Pronto · {ver}"),
    "set.ffmpeg_not_found": ("Not found — select ffmpeg.exe or install FFmpeg", "No encontrado — selecciona ffmpeg.exe o instala FFmpeg", "Não encontrado — selecione ffmpeg.exe ou instale o FFmpeg"),
    "set.ffmpeg_path": ("Custom ffmpeg.exe path", "Ruta personalizada de ffmpeg.exe", "Caminho customizado do ffmpeg.exe"),
    "set.ffmpeg_placeholder": ("Leave empty to auto-detect", "Dejar vacío para detectar automáticamente", "Deixe vazio para detectar automaticamente"),
    "set.browse": ("Browse…", "Buscar…", "Procurar…"),
    "set.vertical_enc": ("Vertical 9:16 encoder", "Codificador vertical 9:16", "Encoder para modo vertical 9:16"),
    "set.auto_reconnect": ("Auto-reconnect dropped destinations", "Reconectar destinos automáticamente", "Reconectar destinos automaticamente se caírem"),
    "set.reconnect_delay": ("Initial reconnect delay (sec)", "Espera inicial de reconexión (seg)", "Espera inicial de reconexão (seg)"),
    "set.card_updates": ("Updates", "Actualizaciones", "Atualizações"),
    "set.auto_update": ("Check for updates automatically", "Buscar actualizaciones automáticamente", "Procurar atualizações automaticamente"),
    "set.check_now": ("Check now", "Comprobar ahora", "Verificar agora"),

    # Rodapé e botões
    "btn.reset": ("Reset defaults", "Restablecer", "Restaurar padrões"),
    "btn.reset_confirm": ("Reset all LStream settings and destinations to defaults?", "Restablecer todos los ajustes y destinos de LStream?", "Restaurar todas as configurações e destinos do LStream para o padrão?"),
    "btn.done": ("Minimize", "Minimizar", "Minimizar"),
    "footer.ffmpeg_ready": ("FFmpeg ready", "FFmpeg listo", "FFmpeg pronto"),
    "footer.ffmpeg_missing": ("FFmpeg missing", "Falta FFmpeg", "FFmpeg ausente"),

    # Bandeja e mensagens
    "msg.already_running": ("LStream is already running in the system tray.", "LStream ya está abierto en la bandeja del sistema.", "O LStream já está aberto na bandeja do sistema."),
    "msg.minimized_tray": ("LStream is still running in the system tray.", "LStream sigue ejecutándose en la bandeja.", "O LStream continua rodando na bandeja do sistema."),
    "tray.open": ("Open LStream", "Abrir LStream", "Abrir LStream"),
    "tray.start": ("Start RTMP Server", "Iniciar servidor RTMP", "Iniciar servidor RTMP"),
    "tray.stop": ("Stop RTMP Server", "Detener servidor RTMP", "Parar servidor RTMP"),
    "tray.update": ("Check for updates", "Buscar actualizaciones", "Procurar atualização"),
    "tray.quit": ("Quit", "Salir", "Sair"),

    # Updater
    "upd.window": ("LStream Update", "Actualización de LStream", "Atualização do LStream"),
    "upd.new": ("LStream {v} is available", "LStream {v} está disponible", "LStream {v} disponível"),
    "upd.current": ("You are currently on v{v}", "Actualmente tienes v{v}", "Você está na versão v{v}"),
    "upd.default_notes": ("Improvements and bug fixes.", "Mejoras y correcciones.", "Melhorias e correções."),
    "upd.skip": ("Skip version", "Omitir versión", "Pular versão"),
    "upd.later": ("Later", "Más tarde", "Depois"),
    "upd.now": ("Update now", "Actualizar ahora", "Atualizar agora"),
    "upd.open_page": ("Open download page", "Abrir página de descarga", "Abrir página de download"),
    "upd.no_write": ("Cannot write to the app folder. Download manually.", "No se puede escribir en la carpeta. Descarga manualmente.", "Sem permissão de escrita na pasta do app. Baixe manualmente."),
    "upd.downloading": ("Downloading update...", "Descargando actualización...", "Baixando atualização..."),
    "upd.progress": ("Downloading... {a:.1f} / {b:.1f} MB", "Descargando... {a:.1f} / {b:.1f} MB", "Baixando... {a:.1f} / {b:.1f} MB"),
    "upd.progress_unknown": ("Downloading... {a:.1f} MB", "Descargando... {a:.1f} MB", "Baixando... {a:.1f} MB"),
    "upd.installing": ("Installing and restarting...", "Instalando y reiniciando...", "Instalando e reiniciando..."),
    "upd.failed": ("Update failed: {e}", "Error al actualizar: {e}", "Falha ao atualizar: {e}"),
    "upd.bad_file": ("Invalid file inside update package.", "Archivo inválido en el paquete.", "Arquivo inválido no pacote de atualização."),
    "upd.missing_files": ("Update package is missing app files.", "Faltan archivos en el paquete.", "Faltam arquivos no pacote de atualização."),
    "upd.check_failed": ("Could not check for updates: {e}", "No se pudo comprobar actualizaciones: {e}", "Não foi possível checar atualizações: {e}"),
    "upd.up_to_date": ("You already have the latest version (v{v}).", "Ya tienes la última versión (v{v}).", "Você já está na última versão (v{v})."),
    "upd.available": ("LStream {v} is available!", "¡LStream {v} está disponible!", "LStream {v} disponível!"),
}

_IDX = {"en": 0, "es": 1, "pt": 2}


def tr(key, **kw):
    entry = S.get(key)
    if entry is None:
        return key
    text = entry[_IDX.get(_lang, 0)]
    return text.format(**kw) if kw else text
