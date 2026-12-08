"""Janela principal do LStream — painel de destinos em cards, setup OBS, logs ao vivo e ajustes."""
import os

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QMessageBox, QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QSpinBox,
                               QStackedWidget, QVBoxLayout, QWidget)

import i18n
import winutil
from config import PLATFORM_PRESETS, VERTICAL_ENCODERS, VIDEO_MODES, make_destination
from i18n import LANGS, tr
from version import __version__
from widgets import (PlatCard, SegmentedControl, ThemeSwitch, Toggle, TopNav, T, _arrow_css,
                     app_icon_pixmap, build_style, set_theme)


def _fmt_uptime(sec):
    s = max(0, int(sec))
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def _divider():
    d = QFrame()
    d.setObjectName("divider")
    return d


class EngineBridge(QObject):
    """Converte callbacks de threads do MultistreamEngine em Qt Signals seguros para a UI."""
    log_added = Signal(object)
    dest_status_changed = Signal(object)
    ingest_state_changed = Signal(bool)


class DestCard(PlatCard):
    """Card individual de plataforma/destino RTMP com toggle ao vivo e telemetria."""
    changed = Signal(dict)
    toggled_live = Signal(str, bool)
    remove_requested = Signal(str)

    def __init__(self, dest_cfg, parent=None):
        preset = PLATFORM_PRESETS.get(dest_cfg.get("platform", "custom"), PLATFORM_PRESETS["custom"])
        super().__init__(preset["accent"], parent)
        self.dest = dest_cfg
        self.dest_id = dest_cfg["id"]
        self._last_state = "stopped"

        v = QVBoxLayout(self)
        v.setContentsMargins(16, 16, 16, 14)
        v.setSpacing(10)

        # Cabeçalho: nome + badge status + toggle
        top = QHBoxLayout()
        top.setSpacing(8)
        if dest_cfg.get("removable"):
            self.name_edit = QLineEdit(dest_cfg.get("name", ""))
            self.name_edit.setPlaceholderText(tr("dest.name_placeholder"))
            self.name_edit.setMaximumWidth(170)
            self.name_edit.textChanged.connect(self._on_edit)
            top.addWidget(self.name_edit)
        else:
            self.name_edit = None
            lbl = QLabel(dest_cfg.get("name", preset["label"]))
            lbl.setObjectName("cardHeader")
            top.addWidget(lbl)

        self.badge = QLabel(tr("st.stopped"))
        self.badge.setObjectName("badge")
        self.badge.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        top.addWidget(self.badge)
        top.addStretch(1)

        self.toggle = Toggle()
        self.toggle.setChecked(bool(dest_cfg.get("enabled", False)))
        self.toggle.toggled.connect(self._on_toggle)
        top.addWidget(self.toggle)
        v.addLayout(top)

        # URL do servidor
        url_lbl = QLabel(tr("dest.url"))
        url_lbl.setObjectName("caption")
        v.addWidget(url_lbl)
        self.url_edit = QLineEdit(dest_cfg.get("url", ""))
        self.url_edit.setPlaceholderText(preset["url_hint"])
        self.url_edit.textChanged.connect(self._on_edit)
        v.addWidget(self.url_edit)

        if dest_cfg.get("platform") == "tiktok":
            note = QLabel(tr("dest.tiktok_note"))
            note.setObjectName("caption")
            note.setWordWrap(True)
            v.addWidget(note)

        # Stream key + ver/ocultar
        key_lbl = QLabel(tr("dest.key"))
        key_lbl.setObjectName("caption")
        v.addWidget(key_lbl)
        kr = QHBoxLayout()
        kr.setSpacing(6)
        self.key_edit = QLineEdit(dest_cfg.get("key", ""))
        self.key_edit.setPlaceholderText(tr("dest.key_placeholder"))
        self.key_edit.setEchoMode(QLineEdit.Password)
        self.key_edit.textChanged.connect(self._on_edit)
        kr.addWidget(self.key_edit, 1)
        self.eye_btn = QPushButton(tr("dest.show_key"))
        self.eye_btn.setObjectName("subtle")
        self.eye_btn.setCursor(Qt.PointingHandCursor)
        self.eye_btn.clicked.connect(self._toggle_key_vis)
        kr.addWidget(self.eye_btn)
        v.addLayout(kr)

        # Modo de envio (Copiar 0% GPU vs Vertical 9:16)
        mr = QHBoxLayout()
        mr.setSpacing(8)
        mode_lbl = QLabel(tr("dest.mode"))
        mode_lbl.setObjectName("caption")
        mr.addWidget(mode_lbl)
        mr.addStretch(1)
        self.mode_seg = SegmentedControl([(k, tr(lbl)) for k, lbl in VIDEO_MODES])
        self.mode_seg.set_value(dest_cfg.get("mode", "copy"))
        self.mode_seg.changed.connect(self._on_mode)
        mr.addWidget(self.mode_seg)
        v.addLayout(mr)

        # Bitrate vertical (só aparece quando Vertical 9:16 está selecionado)
        self.vbr_row = QWidget()
        vbr_l = QHBoxLayout(self.vbr_row)
        vbr_l.setContentsMargins(0, 0, 0, 0)
        vbr_l.setSpacing(8)
        vbr_lbl = QLabel(tr("dest.vbitrate"))
        vbr_lbl.setObjectName("caption")
        vbr_l.addWidget(vbr_lbl)
        vbr_l.addStretch(1)
        self.vbr_spin = QSpinBox()
        self.vbr_spin.setRange(1500, 12000)
        self.vbr_spin.setSingleStep(500)
        self.vbr_spin.setValue(int(dest_cfg.get("vertical_bitrate", 4500)))
        self.vbr_spin.valueChanged.connect(self._on_edit)
        vbr_l.addWidget(self.vbr_spin)
        self.vbr_row.setVisible(dest_cfg.get("mode") == "vertical")
        v.addWidget(self.vbr_row)

        v.addWidget(_divider())

        # Rodapé do card: métricas ao vivo + remover (se custom)
        bot = QHBoxLayout()
        bot.setSpacing(8)
        self.metrics_lbl = QLabel("—")
        self.metrics_lbl.setObjectName("caption")
        bot.addWidget(self.metrics_lbl, 1)
        if dest_cfg.get("removable"):
            rm = QPushButton(tr("dest.remove"))
            rm.setObjectName("danger")
            rm.setCursor(Qt.PointingHandCursor)
            rm.clicked.connect(lambda: self.remove_requested.emit(self.dest_id))
            bot.addWidget(rm)
        v.addLayout(bot)

        self.apply_status("stopped")

    def _toggle_key_vis(self):
        hidden = self.key_edit.echoMode() == QLineEdit.Password
        self.key_edit.setEchoMode(QLineEdit.Normal if hidden else QLineEdit.Password)
        self.eye_btn.setText(tr("dest.hide_key") if hidden else tr("dest.show_key"))

    def _on_edit(self, *_):
        if self.name_edit is not None:
            self.dest["name"] = self.name_edit.text().strip() or "RTMP"
        self.dest["url"] = self.url_edit.text().strip()
        self.dest["key"] = self.key_edit.text().strip()
        self.dest["vertical_bitrate"] = self.vbr_spin.value()
        self.changed.emit(self.dest)

    def _on_mode(self, mode):
        self.dest["mode"] = mode
        self.vbr_row.setVisible(mode == "vertical")
        self.changed.emit(self.dest)

    def _on_toggle(self, on):
        self.dest["enabled"] = bool(on)
        self.toggled_live.emit(self.dest_id, bool(on))

    def set_enabled_silent(self, on):
        self.toggle.blockSignals(True)
        self.toggle.setChecked(bool(on))
        self.toggle.blockSignals(False)
        self.dest["enabled"] = bool(on)

    def apply_status(self, state, bitrate_kbps=0.0, fps=0.0, uptime_sec=0.0, error=""):
        self._last_state = state
        t = T()
        palette = {
            "live": (t["OK"], t["OK_SOFT"]),
            "connecting": (t["WARN"], t["WARN_SOFT"]),
            "reconnecting": (t["WARN"], t["WARN_SOFT"]),
            "waiting": (t["ACC"], t["ACC_SOFT"]),
            "error": (t["ERR"], t["DANGER_BG"]),
            "stopped": (t["MUTED"], t["CONTROL"]),
        }
        fg, bg = palette.get(state, (t["MUTED"], t["CONTROL"]))
        self.badge.setText(tr(f"st.{state}"))
        self.badge.setStyleSheet(f"color: {fg}; background: {bg}; border: 1px solid {fg};")

        if state == "live":
            self.metrics_lbl.setText(f"{bitrate_kbps:,.0f} kbps  ·  {fps:.0f} fps  ·  {_fmt_uptime(uptime_sec)}")
        elif state == "error" and error:
            self.metrics_lbl.setText(error[:68])
        elif state == "reconnecting" and error:
            self.metrics_lbl.setText(f"{tr('st.reconnecting')} ({error[:48]})")
        else:
            self.metrics_lbl.setText("—")

    def refresh_theme(self):
        self.apply_status(self._last_state)
        self.update()


class MainWindow(QWidget):
    def __init__(self, cfg, engine, bridge, on_language_changed=None, on_check_update=None, on_notify=None):
        super().__init__(None, Qt.Window)
        self.cfg = cfg
        self.engine = engine
        self.bridge = bridge
        self._on_language_changed = on_language_changed
        self._on_check_update = on_check_update
        self._on_notify = on_notify
        self.closing_for_rebuild = False
        self._dest_cards = {}  # dest_id -> DestCard
        self._log_filter = "all"

        self.setObjectName("root")
        self.setWindowTitle(tr("app.title"))
        self.resize(1040, 700)
        self.setMinimumSize(860, 580)
        set_theme(self.cfg.get("theme", "dark"))
        self.setStyleSheet(build_style() + _arrow_css())

        self._save_timer = QTimer(self, singleShot=True, interval=400)
        self._save_timer.timeout.connect(self.cfg.save)

        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # ---- Topbar
        topbar = QFrame()
        topbar.setObjectName("topbar")
        topbar.setFixedHeight(58)
        th = QHBoxLayout(topbar)
        th.setContentsMargins(20, 0, 20, 0)
        th.setSpacing(12)

        logo = QLabel()
        logo.setPixmap(app_icon_pixmap(28))
        name = QLabel("LStream")
        nf = name.font()
        nf.setPixelSize(16)
        nf.setBold(True)
        name.setFont(nf)
        ver = QLabel(f"v{__version__}")
        ver.setObjectName("versionBadge")
        ver.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        th.addWidget(logo, 0, Qt.AlignVCenter)
        th.addWidget(name, 0, Qt.AlignVCenter)
        th.addWidget(ver, 0, Qt.AlignVCenter)
        th.addStretch(1)

        self.nav = TopNav()
        self.nav.add_tab("destinations", tr("nav.destinations"))
        self.nav.add_tab("ingest", tr("nav.ingest"))
        self.nav.add_tab("logs", tr("nav.logs"))
        self.nav.add_tab("settings", tr("nav.settings"))
        th.addWidget(self.nav, 0, Qt.AlignVCenter)
        th.addStretch(1)

        self.status_pill = QLabel()
        self.status_pill.setObjectName("statusPill")
        self.status_pill.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        th.addWidget(self.status_pill, 0, Qt.AlignVCenter)

        self.server_btn = QPushButton()
        self.server_btn.setCursor(Qt.PointingHandCursor)
        self.server_btn.clicked.connect(self._toggle_server)
        th.addWidget(self.server_btn, 0, Qt.AlignVCenter)
        root.addWidget(topbar)

        # ---- Conteúdo principal
        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)

        self._build_destinations_page()
        self._build_ingest_page()
        self._build_logs_page()
        self._build_settings_page()

        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(0)

        # ---- Footer
        footer = QWidget()
        footer.setObjectName("footer")
        fh = QHBoxLayout(footer)
        fh.setContentsMargins(20, 10, 20, 10)
        fh.setSpacing(12)
        reset = QPushButton(tr("btn.reset"))
        reset.setObjectName("subtle")
        reset.setCursor(Qt.PointingHandCursor)
        reset.clicked.connect(self._reset_defaults)
        self.theme_switch = ThemeSwitch()
        self.theme_switch.setChecked(self.cfg.get("theme", "dark") != "light")
        self.theme_switch.toggled.connect(self._toggle_theme)
        fh.addWidget(reset)
        fh.addWidget(self.theme_switch)
        fh.addStretch(1)
        self.footer_ffmpeg = QLabel()
        self.footer_ffmpeg.setObjectName("caption")
        fh.addWidget(self.footer_ffmpeg)
        fh.addStretch(1)
        done = QPushButton(tr("btn.done"))
        done.setObjectName("primary")
        done.setCursor(Qt.PointingHandCursor)
        done.setMinimumWidth(96)
        done.clicked.connect(self.close)
        fh.addWidget(done)
        root.addWidget(footer)

        # Sinais do motor
        self.bridge.log_added.connect(self._append_log_entry)
        self.bridge.dest_status_changed.connect(self._on_dest_status)
        self.bridge.ingest_state_changed.connect(lambda _: self._poll_stats())

        # Timer de 1s para atualizar estatísticas do ingest/topbar
        self._stats_timer = QTimer(self, interval=1000)
        self._stats_timer.timeout.connect(self._poll_stats)
        self._stats_timer.start()

        self._load_existing_logs()
        self._refresh_ffmpeg_ui()
        self._poll_stats()

    def showEvent(self, e):
        super().showEvent(e)
        self._apply_titlebar()

    def _apply_titlebar(self):
        dark = self.cfg.get("theme", "dark") != "light"
        winutil.set_dark_titlebar(self, T()["SURFACE"], dark=dark)

    def _scroll_page(self, pad=(24, 20, 24, 24)):
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        inner = QWidget()
        inner.setObjectName("page")
        v = QVBoxLayout(inner)
        v.setContentsMargins(*pad)
        v.setSpacing(14)
        scroll.setWidget(inner)
        return scroll, v

    def _card(self, parent_layout, title, subtitle=None):
        card = QFrame()
        card.setObjectName("card")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(18, 16, 18, 16)
        cv.setSpacing(12)
        h = QLabel(title)
        h.setObjectName("cardHeader")
        cv.addWidget(h)
        if subtitle:
            s = QLabel(subtitle)
            s.setObjectName("cardSub")
            s.setWordWrap(True)
            cv.addWidget(s)
        parent_layout.addWidget(card)
        return cv

    # ------------------------------------------------------------------ Aba 1: Destinos
    def _build_destinations_page(self):
        scroll, v = self._scroll_page()
        head = QHBoxLayout()
        hv = QVBoxLayout()
        hv.setSpacing(2)
        t = QLabel(tr("dest.title"))
        t.setObjectName("pageTitle")
        s = QLabel(tr("dest.sub"))
        s.setObjectName("pageSub")
        s.setWordWrap(True)
        hv.addWidget(t)
        hv.addWidget(s)
        head.addLayout(hv, 1)
        v.addLayout(head)

        # Barra de resumo ao vivo + ações rápidas
        bar = QFrame()
        bar.setObjectName("card")
        bh = QHBoxLayout(bar)
        bh.setContentsMargins(16, 12, 16, 12)
        bh.setSpacing(10)

        self.summary_obs = QLabel(tr("ingest.badge_idle"))
        self.summary_obs.setObjectName("badge")
        bh.addWidget(self.summary_obs)

        self.summary_signal = QLabel("—")
        self.summary_signal.setObjectName("cardSub")
        bh.addWidget(self.summary_signal, 1)

        btn_en_all = QPushButton(tr("dest.enable_all"))
        btn_en_all.setObjectName("subtle")
        btn_en_all.setCursor(Qt.PointingHandCursor)
        btn_en_all.clicked.connect(lambda: self._set_all_enabled(True))
        bh.addWidget(btn_en_all)

        btn_dis_all = QPushButton(tr("dest.disable_all"))
        btn_dis_all.setObjectName("subtle")
        btn_dis_all.setCursor(Qt.PointingHandCursor)
        btn_dis_all.clicked.connect(lambda: self._set_all_enabled(False))
        bh.addWidget(btn_dis_all)

        btn_add = QPushButton(tr("dest.add_custom"))
        btn_add.setObjectName("primary")
        btn_add.setCursor(Qt.PointingHandCursor)
        btn_add.clicked.connect(self._add_custom_destination)
        bh.addWidget(btn_add)
        v.addWidget(bar)

        # Grid 2 colunas de destinos
        self.dest_grid_wrap = QWidget()
        self.dest_grid = QGridLayout(self.dest_grid_wrap)
        self.dest_grid.setContentsMargins(0, 0, 0, 0)
        self.dest_grid.setHorizontalSpacing(14)
        self.dest_grid.setVerticalSpacing(14)
        v.addWidget(self.dest_grid_wrap)
        v.addStretch(1)

        self._rebuild_dest_cards()
        self.stack.addWidget(scroll)

    def _rebuild_dest_cards(self):
        while self.dest_grid.count():
            item = self.dest_grid.takeAt(0)
            w = item.widget()
            if w:
                w.deleteLater()
        self._dest_cards.clear()

        for idx, d in enumerate(self.cfg.get("destinations", [])):
            card = DestCard(d)
            card.changed.connect(self._on_dest_edited)
            card.toggled_live.connect(self._on_dest_toggled)
            card.remove_requested.connect(self._remove_destination)
            st = self.engine.dest_status(d["id"])
            card.apply_status(st.state, st.bitrate_kbps, st.fps, st.uptime_sec, st.error)
            self._dest_cards[d["id"]] = card
            self.dest_grid.addWidget(card, idx // 2, idx % 2)
        self.dest_grid.setColumnStretch(0, 1)
        self.dest_grid.setColumnStretch(1, 1)
        self._rebuild_log_filter()

    def _on_dest_edited(self, _dest):
        self._save_timer.start()

    def _on_dest_toggled(self, dest_id, on):
        self.cfg.save()
        dest = next((d for d in self.cfg["destinations"] if d["id"] == dest_id), None)
        if not dest:
            return
        if on:
            if not dest.get("url"):
                card = self._dest_cards.get(dest_id)
                if card:
                    card.set_enabled_silent(False)
                    card.apply_status("error", error=tr("dest.missing_creds"))
                self.cfg.save()
                return
            if not self.engine.ffmpeg_path:
                card = self._dest_cards.get(dest_id)
                if card:
                    card.set_enabled_silent(False)
                    card.apply_status("error", error=tr("dest.ffmpeg_missing"))
                self.cfg.save()
                return
            if not self.engine.server.is_running():
                self.engine.start_server()
            self.engine.start_destination(dest)
        else:
            self.engine.stop_destination(dest_id)
        self._poll_stats()

    def _set_all_enabled(self, on):
        for d in self.cfg["destinations"]:
            if on and not (d.get("url") and d.get("key")):
                continue
            card = self._dest_cards.get(d["id"])
            if card:
                card.set_enabled_silent(on)
            d["enabled"] = on
        self.cfg.save()
        if on and not self.engine.server.is_running():
            self.engine.start_server()
        self.engine.sync_destinations()
        self._poll_stats()

    def _add_custom_destination(self):
        n = sum(1 for d in self.cfg["destinations"] if d.get("platform") == "custom") + 1
        d = make_destination("custom", f"RTMP #{n}", url="", key="", enabled=False, removable=True)
        self.cfg["destinations"].append(d)
        self.cfg.save()
        self._rebuild_dest_cards()

    def _remove_destination(self, dest_id):
        self.engine.stop_destination(dest_id)
        self.cfg["destinations"] = [d for d in self.cfg["destinations"] if d["id"] != dest_id]
        self.cfg.save()
        self._rebuild_dest_cards()

    def _on_dest_status(self, st):
        card = self._dest_cards.get(st.dest_id)
        if card:
            card.apply_status(st.state, st.bitrate_kbps, st.fps, st.uptime_sec, st.error)
        self._poll_stats()

    # ------------------------------------------------------------------ Aba 2: OBS / Ingest
    def _build_ingest_page(self):
        scroll, v = self._scroll_page()
        t = QLabel(tr("ingest.title"))
        t.setObjectName("pageTitle")
        s = QLabel(tr("ingest.sub"))
        s.setObjectName("pageSub")
        s.setWordWrap(True)
        v.addWidget(t)
        v.addWidget(s)

        # Card 1: copiar dados para o OBS
        c1 = self._card(v, tr("ingest.card_obs"), tr("ingest.card_obs_sub"))
        self.obs_url_edit = QLineEdit()
        self.obs_url_edit.setReadOnly(True)
        self.obs_key_edit = QLineEdit()
        self.obs_key_edit.setReadOnly(True)

        for lbl_key, edit in (("ingest.server_url", self.obs_url_edit), ("ingest.stream_key", self.obs_key_edit)):
            row = QHBoxLayout()
            row.setSpacing(10)
            lb = QLabel(tr(lbl_key))
            lb.setObjectName("rowLabel")
            lb.setMinimumWidth(145)
            row.addWidget(lb)
            row.addWidget(edit, 1)
            cp = QPushButton(tr("ingest.copy"))
            cp.setCursor(Qt.PointingHandCursor)
            cp.clicked.connect(lambda _=False, e=edit, b=cp: self._copy_field(e, b))
            row.addWidget(cp)
            c1.addLayout(row)

        # Card 2: configurações do servidor RTMP local
        c2 = self._card(v, tr("ingest.card_local"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)

        grid.addWidget(QLabel(tr("ingest.port")), 0, 0)
        self.port_spin = QSpinBox()
        self.port_spin.setRange(1024, 65535)
        self.port_spin.setValue(int(self.cfg.get("rtmp_port", 1935)))
        grid.addWidget(self.port_spin, 0, 1)

        grid.addWidget(QLabel(tr("ingest.app")), 0, 2)
        self.app_edit = QLineEdit(self.cfg.get("rtmp_app", "live"))
        grid.addWidget(self.app_edit, 0, 3)

        grid.addWidget(QLabel(tr("ingest.stream_key")), 1, 0)
        self.rtmp_key_edit = QLineEdit(self.cfg.get("rtmp_key", "lstream"))
        grid.addWidget(self.rtmp_key_edit, 1, 1, 1, 3)
        c2.addLayout(grid)

        self.any_key_tgl = self._add_toggle_row(c2, tr("ingest.any_key"), self.cfg.get("accept_any_key", True))
        self.auto_srv_tgl = self._add_toggle_row(c2, tr("ingest.auto_start"), self.cfg.get("auto_start_server", True))
        self.auto_rel_tgl = self._add_toggle_row(c2, tr("ingest.auto_relay"), self.cfg.get("auto_relay_on_ingest", True))

        arow = QHBoxLayout()
        arow.addStretch(1)
        apply_btn = QPushButton(tr("ingest.apply_restart"))
        apply_btn.setObjectName("primary")
        apply_btn.setCursor(Qt.PointingHandCursor)
        apply_btn.clicked.connect(self._apply_ingest_settings)
        arow.addWidget(apply_btn)
        c2.addLayout(arow)

        # Card 3: Diagnóstico do sinal de entrada
        c3 = self._card(v, tr("ingest.card_diag"), tr("ingest.waiting_signal"))
        tiles = QHBoxLayout()
        tiles.setSpacing(10)
        self.diag_status = self._stat_tile(tiles, tr("ingest.stat_status"), "—")
        self.diag_bitrate = self._stat_tile(tiles, tr("ingest.stat_bitrate"), "0 kbps")
        self.diag_video = self._stat_tile(tiles, tr("ingest.stat_video"), "—")
        self.diag_uptime = self._stat_tile(tiles, tr("ingest.stat_uptime"), "00:00:00")
        c3.addLayout(tiles)

        v.addStretch(1)
        self._refresh_obs_fields()
        self.stack.addWidget(scroll)

    def _stat_tile(self, parent_layout, label, initial):
        box = QFrame()
        box.setObjectName("statTile")
        bv = QVBoxLayout(box)
        bv.setContentsMargins(14, 10, 14, 10)
        bv.setSpacing(4)
        cap = QLabel(label)
        cap.setObjectName("caption")
        val = QLabel(initial)
        val.setObjectName("metricVal")
        bv.addWidget(cap)
        bv.addWidget(val)
        parent_layout.addWidget(box, 1)
        return val

    def _add_toggle_row(self, layout, label, checked, on_change=None):
        row = QHBoxLayout()
        lb = QLabel(label)
        lb.setObjectName("rowLabel")
        row.addWidget(lb, 1)
        tgl = Toggle()
        tgl.setChecked(bool(checked))
        if on_change:
            tgl.toggled.connect(on_change)
        row.addWidget(tgl)
        layout.addLayout(row)
        return tgl

    def _refresh_obs_fields(self):
        host = self.cfg.get("rtmp_host", "127.0.0.1")
        port = self.cfg.get("rtmp_port", 1935)
        app = (self.cfg.get("rtmp_app", "live") or "live").strip("/")
        self.obs_url_edit.setText(f"rtmp://{host}:{port}/{app}")
        self.obs_key_edit.setText(self.cfg.get("rtmp_key", "lstream"))

    def _copy_field(self, edit, btn):
        QGuiApplication.clipboard().setText(edit.text())
        orig = tr("ingest.copy")
        btn.setText(tr("ingest.copied"))
        QTimer.singleShot(1400, lambda: btn.setText(orig))

    def _apply_ingest_settings(self):
        self.cfg["rtmp_port"] = self.port_spin.value()
        self.cfg["rtmp_app"] = self.app_edit.text().strip("/") or "live"
        self.cfg["rtmp_key"] = self.rtmp_key_edit.text().strip() or "lstream"
        self.cfg["accept_any_key"] = self.any_key_tgl.isChecked()
        self.cfg["auto_start_server"] = self.auto_srv_tgl.isChecked()
        self.cfg["auto_relay_on_ingest"] = self.auto_rel_tgl.isChecked()
        self.cfg.save()
        self._refresh_obs_fields()
        self.engine.restart_server()
        self._poll_stats()

    # ------------------------------------------------------------------ Aba 3: Logs
    def _build_logs_page(self):
        page = QWidget()
        page.setObjectName("page")
        v = QVBoxLayout(page)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(12)

        t = QLabel(tr("logs.title"))
        t.setObjectName("pageTitle")
        s = QLabel(tr("logs.sub"))
        s.setObjectName("pageSub")
        v.addWidget(t)
        v.addWidget(s)

        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.log_filter_cb = QComboBox()
        self.log_filter_cb.setMinimumWidth(200)
        self.log_filter_cb.currentIndexChanged.connect(self._on_log_filter_changed)
        bar.addWidget(self.log_filter_cb)
        bar.addStretch(1)

        cp = QPushButton(tr("logs.copy"))
        cp.setCursor(Qt.PointingHandCursor)
        cp.clicked.connect(lambda: QGuiApplication.clipboard().setText(self.log_view.toPlainText()))
        bar.addWidget(cp)

        clr = QPushButton(tr("logs.clear"))
        clr.setObjectName("subtle")
        clr.setCursor(Qt.PointingHandCursor)
        clr.clicked.connect(self._clear_logs)
        bar.addWidget(clr)
        v.addLayout(bar)

        self.log_view = QPlainTextEdit()
        self.log_view.setObjectName("logView")
        self.log_view.setReadOnly(True)
        self.log_view.setMaximumBlockCount(800)
        v.addWidget(self.log_view, 1)

        self._rebuild_log_filter()
        self.stack.addWidget(page)

    def _rebuild_log_filter(self):
        if not hasattr(self, "log_filter_cb"):
            return
        cur = self._log_filter
        self.log_filter_cb.blockSignals(True)
        self.log_filter_cb.clear()
        self.log_filter_cb.addItem(tr("logs.filter_all"), "all")
        self.log_filter_cb.addItem("RTMP Server", "server")
        for d in self.cfg.get("destinations", []):
            self.log_filter_cb.addItem(d.get("name", d["id"]), d["id"])
        idx = self.log_filter_cb.findData(cur)
        self.log_filter_cb.setCurrentIndex(max(0, idx))
        self.log_filter_cb.blockSignals(False)

    def _on_log_filter_changed(self):
        self._log_filter = self.log_filter_cb.currentData() or "all"
        self._load_existing_logs()

    def _load_existing_logs(self):
        if not hasattr(self, "log_view"):
            return
        self.log_view.clear()
        for ts, src, msg in list(self.engine.logs):
            if self._log_filter == "all" or self._log_filter == src:
                self.log_view.appendPlainText(f"[{ts}] {msg}")

    def _append_log_entry(self, entry):
        ts, src, msg = entry
        if self._log_filter == "all" or self._log_filter == src:
            self.log_view.appendPlainText(f"[{ts}] {msg}")

    def _clear_logs(self):
        self.engine.logs.clear()
        self.log_view.clear()

    # ------------------------------------------------------------------ Aba 4: Ajustes
    def _build_settings_page(self):
        scroll, v = self._scroll_page()
        t = QLabel(tr("set.title"))
        t.setObjectName("pageTitle")
        s = QLabel(tr("set.sub"))
        s.setObjectName("pageSub")
        v.addWidget(t)
        v.addWidget(s)

        # Geral
        c1 = self._card(v, tr("set.card_general"))
        lrow = QHBoxLayout()
        lrow.addWidget(QLabel(tr("set.language")), 1)
        lang_cb = QComboBox()
        lang_cb.setMinimumWidth(180)
        for code, label in LANGS:
            lang_cb.addItem(label, code)
        lang_cb.setCurrentIndex(max(0, lang_cb.findData(self.cfg.get("language", "pt"))))
        lang_cb.currentIndexChanged.connect(lambda _: self._change_lang(lang_cb.currentData()))
        lrow.addWidget(lang_cb)
        c1.addLayout(lrow)

        self._add_toggle_row(c1, tr("set.minimize_tray"), self.cfg.get("minimize_to_tray", True),
                             lambda on: self._set_cfg("minimize_to_tray", on))
        self._add_toggle_row(c1, tr("set.autostart"), self.cfg.get("autostart", False),
                             self._toggle_autostart)

        # Motor FFmpeg
        c2 = self._card(v, tr("set.card_engine"))
        srow = QHBoxLayout()
        srow.addWidget(QLabel(tr("set.ffmpeg_status")), 1)
        self.ffmpeg_status_lbl = QLabel()
        self.ffmpeg_status_lbl.setObjectName("badge")
        srow.addWidget(self.ffmpeg_status_lbl)
        c2.addLayout(srow)

        prow = QHBoxLayout()
        prow.setSpacing(8)
        prow.addWidget(QLabel(tr("set.ffmpeg_path")))
        self.ffmpeg_edit = QLineEdit(self.cfg.get("ffmpeg_path", ""))
        self.ffmpeg_edit.setPlaceholderText(tr("set.ffmpeg_placeholder"))
        self.ffmpeg_edit.editingFinished.connect(self._on_ffmpeg_path_changed)
        prow.addWidget(self.ffmpeg_edit, 1)
        browse = QPushButton(tr("set.browse"))
        browse.setCursor(Qt.PointingHandCursor)
        browse.clicked.connect(self._browse_ffmpeg)
        prow.addWidget(browse)
        c2.addLayout(prow)

        erow = QHBoxLayout()
        erow.addWidget(QLabel(tr("set.vertical_enc")), 1)
        enc_cb = QComboBox()
        enc_cb.setMinimumWidth(210)
        for val, label in VERTICAL_ENCODERS:
            enc_cb.addItem(tr(label) if label.startswith("enc.") else label, val)
        enc_cb.setCurrentIndex(max(0, enc_cb.findData(self.cfg.get("vertical_encoder", "auto"))))
        enc_cb.currentIndexChanged.connect(lambda _: self._set_cfg("vertical_encoder", enc_cb.currentData()))
        erow.addWidget(enc_cb)
        c2.addLayout(erow)

        self._add_toggle_row(c2, tr("set.auto_reconnect"), self.cfg.get("auto_reconnect", True),
                             lambda on: self._set_cfg("auto_reconnect", on))
        drow = QHBoxLayout()
        drow.addWidget(QLabel(tr("set.reconnect_delay")), 1)
        dspin = QSpinBox()
        dspin.setRange(1, 30)
        dspin.setValue(int(self.cfg.get("reconnect_delay", 3)))
        dspin.valueChanged.connect(lambda val: self._set_cfg("reconnect_delay", val))
        drow.addWidget(dspin)
        c2.addLayout(drow)

        # Atualizações
        c3 = self._card(v, tr("set.card_updates"))
        self._add_toggle_row(c3, tr("set.auto_update"), self.cfg.get("auto_update", True),
                             lambda on: self._set_cfg("auto_update", on))
        urow = QHBoxLayout()
        urow.addStretch(1)
        chk_btn = QPushButton(tr("set.check_now"))
        chk_btn.setCursor(Qt.PointingHandCursor)
        chk_btn.clicked.connect(lambda: self._on_check_update() if self._on_check_update else None)
        urow.addWidget(chk_btn)
        c3.addLayout(urow)

        v.addStretch(1)
        self.stack.addWidget(scroll)

    def _set_cfg(self, key, val):
        self.cfg[key] = val
        self._save_timer.start()

    def _toggle_autostart(self, on):
        self.cfg["autostart"] = bool(on)
        winutil.set_autostart(bool(on))
        self.cfg.save()

    def _change_lang(self, code):
        if not code or code == self.cfg.get("language"):
            return
        self.cfg["language"] = code
        self.cfg.save()
        i18n.set_lang(code)
        if self._on_language_changed:
            self._on_language_changed()

    def _browse_ffmpeg(self):
        path, _ = QFileDialog.getOpenFileName(self, "ffmpeg.exe", "", "FFmpeg (ffmpeg.exe);;All files (*)")
        if path:
            self.ffmpeg_edit.setText(path)
            self._on_ffmpeg_path_changed()

    def _on_ffmpeg_path_changed(self):
        self.cfg["ffmpeg_path"] = self.ffmpeg_edit.text().strip()
        self.cfg.save()
        self.engine.refresh_ffmpeg()
        self._refresh_ffmpeg_ui()

    def _refresh_ffmpeg_ui(self):
        t = T()
        if self.engine.ffmpeg_path:
            encs = ", ".join(sorted(self.engine.ffmpeg_encoders))
            ver_txt = f"{self.engine.ffmpeg_version}" + (f" ({encs})" if encs else "")
            self.ffmpeg_status_lbl.setText(tr("set.ffmpeg_ok", ver=ver_txt))
            self.ffmpeg_status_lbl.setStyleSheet(f"color: {t['OK']}; background: {t['OK_SOFT']}; border: 1px solid {t['OK']};")
            self.footer_ffmpeg.setText(f"{tr('footer.ffmpeg_ready')} · {self.engine.ffmpeg_version}")
        else:
            self.ffmpeg_status_lbl.setText(tr("set.ffmpeg_not_found"))
            self.ffmpeg_status_lbl.setStyleSheet(f"color: {t['ERR']}; background: {t['DANGER_BG']}; border: 1px solid {t['ERR']};")
            self.footer_ffmpeg.setText(tr("footer.ffmpeg_missing"))

    # ------------------------------------------------------------------ Ações globais & Polling
    def _toggle_server(self):
        if self.engine.server.is_running():
            self.engine.stop_server()
        else:
            self.engine.start_server()
        self._poll_stats()

    def _poll_stats(self):
        st = self.engine.server.stats()
        live_dests = self.engine.active_live_count()
        t = T()

        # Botão servidor + status pill no topo
        if st.server_running:
            self.server_btn.setText(tr("server.stop"))
            self.server_btn.setObjectName("stopBtn")
        else:
            self.server_btn.setText(tr("server.start"))
            self.server_btn.setObjectName("primary")
        self.server_btn.style().unpolish(self.server_btn)
        self.server_btn.style().polish(self.server_btn)

        if st.error:
            self.status_pill.setText(f"●  {tr('server.error')}")
            self.status_pill.setStyleSheet(f"color: {t['ERR']}; border-color: {t['ERR']};")
        elif st.live:
            self.status_pill.setText(f"●  {tr('server.live', n=live_dests)}")
            self.status_pill.setStyleSheet(f"color: {t['OK']}; border-color: {t['OK']};")
        elif st.server_running:
            self.status_pill.setText(f"●  {tr('server.listening')}")
            self.status_pill.setStyleSheet(f"color: {t['ACC']}; border-color: {t['LINE_STRONG']};")
        else:
            self.status_pill.setText(f"●  {tr('server.stopped')}")
            self.status_pill.setStyleSheet(f"color: {t['MUTED']}; border-color: {t['LINE']};")

        # Barra de resumo na aba Destinos + Diagnóstico na aba OBS/Ingest
        if st.live:
            self.summary_obs.setText(tr("ingest.badge_live"))
            self.summary_obs.setStyleSheet(f"color: {t['OK']}; background: {t['OK_SOFT']}; border: 1px solid {t['OK']};")
            res = f"{st.width}x{st.height}" if st.width and st.height else ""
            parts = [p for p in (res, st.video_codec, f"{st.fps:.0f} fps" if st.fps else "",
                                 f"{st.bitrate_kbps:,.0f} kbps" if st.bitrate_kbps else "",
                                 _fmt_uptime(st.uptime_sec)) if p]
            self.summary_signal.setText("  ·  ".join(parts) or "Live")
            self.diag_status.setText(tr("ingest.badge_live"))
            self.diag_bitrate.setText(f"{st.bitrate_kbps:,.0f} kbps")
            self.diag_video.setText(" · ".join(p for p in (res, f"{st.fps:.0f} fps" if st.fps else "", st.video_codec) if p) or "—")
            self.diag_uptime.setText(_fmt_uptime(st.uptime_sec))
        else:
            self.summary_obs.setText(tr("ingest.badge_idle"))
            self.summary_obs.setStyleSheet(f"color: {t['MUTED']}; background: {t['CONTROL']}; border: 1px solid {t['LINE_STRONG']};")
            self.summary_signal.setText(f"rtmp://{self.cfg['rtmp_host']}:{self.cfg['rtmp_port']}/{self.cfg['rtmp_app']}")
            self.diag_status.setText(tr("server.listening") if st.server_running else tr("server.stopped"))
            self.diag_bitrate.setText("0 kbps")
            self.diag_video.setText("—")
            self.diag_uptime.setText("00:00:00")

    def _toggle_theme(self, dark):
        self.cfg["theme"] = "dark" if dark else "light"
        self.cfg.save()
        set_theme(self.cfg["theme"])
        self.setStyleSheet(build_style() + _arrow_css())
        self.nav.refresh_icons()
        for c in self._dest_cards.values():
            c.refresh_theme()
        self._refresh_ffmpeg_ui()
        self._poll_stats()
        self._apply_titlebar()

    def _reset_defaults(self):
        ans = QMessageBox.question(self, "LStream", tr("btn.reset_confirm"))
        if ans != QMessageBox.Yes:
            return
        self.engine.stop_server()
        self.cfg.reset()
        self.cfg.save()
        if self._on_language_changed:
            self._on_language_changed()

    def closeEvent(self, e):
        if self.closing_for_rebuild:
            e.accept()
            return
        if self.cfg.get("minimize_to_tray", True):
            e.ignore()
            self.hide()
            if self._on_notify:
                self._on_notify(tr("msg.minimized_tray"), 2500)
        else:
            e.accept()
