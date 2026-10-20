from __future__ import annotations

from pathlib import Path
import queue

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from babel.adapters.audio.windows.output_loopback import OutputDevice, list_wasapi_outputs
from babel.adapters.audio.windows.wasapi_microphone import InputDevice, list_wasapi_microphones
from babel.adapters.teams.window_titles import CachedCallParticipant
from babel.adapters.windows_user import local_display_name
from babel.application.live_microphone import (
    MIN_VOICE_RMS,
    LiveMicrophoneSession,
    SessionEvent,
)
from babel.application.local_models import ModelPreloader
from babel.domain.types import AudioSource, TranscriptMessage, TranslationDirection


_SPEAKER_CARD_COLORS = ("#edf5f8", "#f1eafa", "#eaf4e6", "#fff1df", "#f9e9eb", "#e8edfa")
_UNTRANSLATED_NOTE = "Transcripción provisional; todavía no traducida"
# Session events are drained on this period; it bounds the extra delay before text appears.
_EVENT_POLL_MS = 20


class MessageCard(QFrame):
    def __init__(self, message: TranscriptMessage, background_color: str) -> None:
        super().__init__()
        self.timestamp = message.timestamp
        self.setObjectName("messageCard")
        self.setStyleSheet(
            f"QFrame#messageCard {{ background: {background_color}; "
            "border: 1px solid #d4e7ed; border-radius: 10px; }"
        )
        layout = QVBoxLayout(self)
        source = "Micrófono" if message.source is AudioSource.LOCAL_MICROPHONE else "Teams"
        header = QLabel(f"{message.author_label} · {source} · {message.timestamp.strftime('%H:%M:%S')}")
        header.setObjectName("messageSource")
        original = QLabel(message.original_text)
        original.setWordWrap(True)
        original.setObjectName("messageOriginal")
        translated = QLabel(message.translated_text)
        translated.setWordWrap(True)
        translated.setObjectName("messageTranslation")
        layout.addWidget(header)
        layout.addWidget(original)
        layout.addWidget(translated)


class HypothesisCard(QFrame):
    def __init__(
        self,
        source: AudioSource,
        author: str,
        text: str,
        background_color: str,
        utterance_id: int | None = None,
    ) -> None:
        super().__init__()
        self.utterance_id = utterance_id
        self.setObjectName("hypothesisCard")
        self.setStyleSheet(
            f"QFrame#hypothesisCard {{ background: {background_color}; "
            "border: 1px dashed #91a8b6; border-radius: 10px; }"
        )
        layout = QVBoxLayout(self)
        self._origin = "Micrófono" if source is AudioSource.LOCAL_MICROPHONE else "Teams"
        self._header = QLabel(f"{author} · {self._origin} · provisional")
        self._header.setObjectName("messageSource")
        self._text = QLabel(text)
        self._text.setWordWrap(True)
        self._text.setObjectName("messageOriginal")
        self._note = QLabel(_UNTRANSLATED_NOTE)
        self._note.setWordWrap(True)
        self._note.setObjectName("messageTranslation")
        layout.addWidget(self._header)
        layout.addWidget(self._text)
        layout.addWidget(self._note)

    def set_text(self, text: str) -> None:
        self._text.setText(text)

    def set_author(self, author: str) -> None:
        self._header.setText(f"{author} · {self._origin} · provisional")

    def set_translation(self, translation: str | None) -> None:
        # The header already marks the whole card as provisional.
        self._note.setText(translation or _UNTRANSLATED_NOTE)


class MainWindow(QMainWindow):
    def __init__(self, models_dir: Path, model_preloader: ModelPreloader | None = None) -> None:
        super().__init__()
        self._models_dir = models_dir
        self._model_preloader = model_preloader
        self._shown_preload_status: str | None = None
        self._devices: list[InputDevice] = []
        self._outputs: list[OutputDevice] = []
        self._remote_participant: str | None = None
        self._session: LiveMicrophoneSession | None = None
        self._teams_signal_reported = False
        self._degraded_sources: set[AudioSource] = set()
        self._behind_sources: set[AudioSource] = set()
        self._speaker_colors: dict[str, str] = {}
        self._hypothesis_cards: dict[AudioSource, HypothesisCard] = {}
        self._confirmed_message_count = 0
        self._active_local_user_name = ""
        self._terminal_message: str | None = None
        self.setWindowTitle("Babel")
        self.resize(940, 720)
        self.setMinimumSize(780, 600)
        self._build_ui()
        self._load_devices()
        self._prefill_local_name()

        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self._poll_events)
        self._poll_timer.start(_EVENT_POLL_MS)

    def _build_ui(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        page = QVBoxLayout(root)
        page.setContentsMargins(28, 24, 28, 24)
        page.setSpacing(16)

        title = QLabel("Babel")
        title.setObjectName("title")
        subtitle = QLabel("Transcripción y traducción local en directo")
        subtitle.setObjectName("subtitle")
        page.addWidget(title)
        page.addWidget(subtitle)

        warning = QFrame()
        warning.setObjectName("blockedCard")
        warning_layout = QVBoxLayout(warning)
        self._teams_status = QLabel("Teams: etiquetas acústicas experimentales")
        self._teams_status.setObjectName("blockedTitle")
        self._teams_detail = QLabel(
            "En una llamada 1 a 1, Babel toma el nombre de la otra persona del título de la ventana de llamada de Teams. En reuniones de grupo usa etiquetas acústicas experimentales («Participante N» o «Voz sin clasificar»), que no son identidades reales. El micrófono usa el nombre de tu cuenta de Windows, editable. Babel capta todo lo que suena en la salida elegida, no solo Teams: evita reproducir otros sonidos durante la llamada."
        )
        self._teams_detail.setWordWrap(True)
        warning_layout.addWidget(self._teams_status)
        warning_layout.addWidget(self._teams_detail)
        page.addWidget(warning)

        controls = QFrame()
        controls.setObjectName("controlsCard")
        controls_layout = QVBoxLayout(controls)
        controls_layout.setSpacing(10)
        first_row = QHBoxLayout()
        self._device_combo = QComboBox()
        self._device_combo.setMinimumWidth(250)
        self._device_combo.addItem("Selecciona micrófono WASAPI…", None)
        self._user_name_input = QLineEdit()
        self._user_name_input.setPlaceholderText("Tu nombre (solo esta sesión)")
        self._user_name_input.setAccessibleName("Tu nombre para identificar el micrófono local")
        first_row.addWidget(self._device_combo, 1)
        first_row.addWidget(self._user_name_input, 1)
        controls_layout.addLayout(first_row)

        output_row = QHBoxLayout()
        self._output_combo = QComboBox()
        self._output_combo.addItem("Selecciona la salida de audio a capturar…", None)
        self._output_combo.setAccessibleName("Salida de audio a capturar; incluye todas las aplicaciones")
        output_note = QLabel("Capta todo lo que suena en esa salida, no solo Teams")
        output_note.setObjectName("muted")
        # Bluetooth headsets expose a Hands-Free endpoint only while a call uses them.
        self._refresh_button = QPushButton("Actualizar dispositivos")
        self._refresh_button.clicked.connect(self._refresh_devices)
        output_row.addWidget(self._output_combo, 1)
        output_row.addWidget(output_note, 1)
        output_row.addWidget(self._refresh_button)
        controls_layout.addLayout(output_row)

        second_row = QHBoxLayout()
        self._direction_combo = QComboBox()
        self._direction_combo.addItem("Selecciona dirección…", None)
        for direction in TranslationDirection:
            self._direction_combo.addItem(direction.display_name, direction.value)
        self._engine_label = QLabel("ASR streaming NeMo · CPU local")
        self._engine_label.setObjectName("muted")
        second_row.addWidget(self._direction_combo, 1)
        second_row.addWidget(self._engine_label, 1)
        controls_layout.addLayout(second_row)

        buttons = QHBoxLayout()
        self._start_button = QPushButton("Iniciar sesión en directo")
        self._start_button.setObjectName("primaryButton")
        self._stop_button = QPushButton("Detener y descartar")
        self._stop_button.setEnabled(False)
        self._state_label = QLabel("Inactivo")
        self._state_label.setObjectName("stateLabel")
        buttons.addWidget(self._start_button)
        buttons.addWidget(self._stop_button)
        buttons.addStretch(1)
        buttons.addWidget(self._state_label)
        controls_layout.addLayout(buttons)

        audio_levels = QHBoxLayout()
        self._teams_audio_level = QLabel("Teams: sin chunk")
        self._teams_audio_level.setObjectName("teamsAudioLevel")
        self._microphone_audio_level = QLabel("Micrófono: sin chunk")
        self._microphone_audio_level.setObjectName("microphoneAudioLevel")
        for indicator in (self._teams_audio_level, self._microphone_audio_level):
            indicator.setStyleSheet("color: #526778; font-size: 9pt;")
            indicator.setToolTip(
                "RMS del último bloque y decisión de envío al ASR. El nivel no detecta voz."
            )
            audio_levels.addWidget(indicator, 1)
        controls_layout.addLayout(audio_levels)
        page.addWidget(controls)

        self._start_button.clicked.connect(self._start_session)
        self._stop_button.clicked.connect(self._stop_session)

        section_header = QHBoxLayout()
        section_title = QLabel("Sesión en directo")
        section_title.setObjectName("sectionTitle")
        self._message_count = QLabel("0 mensajes")
        self._message_count.setObjectName("muted")
        section_header.addWidget(section_title)
        section_header.addStretch(1)
        section_header.addWidget(self._message_count)
        page.addLayout(section_header)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setObjectName("chatScroll")
        self._chat = QWidget()
        self._chat_layout = QVBoxLayout(self._chat)
        self._chat_layout.setContentsMargins(12, 12, 12, 12)
        self._chat_layout.setSpacing(10)
        self._chat_layout.addStretch(1)
        self._scroll.setWidget(self._chat)
        page.addWidget(self._scroll, 1)

        self.setStyleSheet(
            "QMainWindow, QWidget { background: #f4f7fa; color: #182430; font-family: 'Segoe UI'; font-size: 10pt; }"
            "#title { font-size: 25pt; font-weight: 700; color: #16324f; }"
            "#subtitle, #muted { color: #66798a; }"
            "#sectionTitle { font-size: 15pt; font-weight: 650; }"
            "#blockedCard { background: #fff5e8; border: 1px solid #f1c98d; border-radius: 12px; }"
            "#blockedTitle { font-weight: 700; color: #8b4b00; }"
            "#controlsCard { background: white; border: 1px solid #dfe7ee; border-radius: 12px; }"
            "QComboBox { background: white; border: 1px solid #bac8d5; border-radius: 7px; padding: 8px; }"
            "QLineEdit { background: white; border: 1px solid #bac8d5; border-radius: 7px; padding: 8px; }"
            "QPushButton { border: 1px solid #bac8d5; border-radius: 7px; padding: 9px 14px; background: white; }"
            "QPushButton:disabled { color: #91a0ad; background: #eef2f5; }"
            "#primaryButton { background: #155e75; color: white; border: none; font-weight: 650; }"
            "#primaryButton:disabled { background: #aec0c7; color: white; }"
            "#stateLabel { color: #155e75; font-weight: 650; }"
            "#chatScroll { border: 1px solid #dfe7ee; border-radius: 12px; background: white; }"
            "#messageCard { background: #edf5f8; border: 1px solid #d4e7ed; border-radius: 10px; }"
            "#hypothesisCard { background: #f4f7fa; border: 1px dashed #91a8b6; border-radius: 10px; }"
            "#messageSource { color: #155e75; font-size: 9pt; font-weight: 700; }"
            "#messageOriginal { font-size: 11pt; }"
            "#messageTranslation { color: #526778; }"
        )

    def _prefill_local_name(self) -> None:
        # The Windows account name labels the microphone; the field stays editable.
        if self._user_name_input.text().strip():
            return
        try:
            name = local_display_name()
        except Exception:
            name = None
        if name:
            self._user_name_input.setText(name)

    def _set_device_controls_enabled(self, enabled: bool) -> None:
        # The capture devices are fixed for a running session.
        for widget in (self._device_combo, self._output_combo, self._refresh_button):
            widget.setEnabled(enabled)

    def _refresh_devices(self) -> None:
        selected_output = self._output_combo.currentText()
        selected_microphone = self._device_combo.currentText()
        for combo in (self._output_combo, self._device_combo):
            while combo.count() > 1:
                combo.removeItem(1)
        self._load_devices(prefer_default_output=False)
        for combo, text in (
            (self._output_combo, selected_output),
            (self._device_combo, selected_microphone),
        ):
            index = combo.findText(text)
            if index > 0:
                combo.setCurrentIndex(index)

    def _load_devices(self, prefer_default_output: bool = True) -> None:
        try:
            self._outputs = list_wasapi_outputs()
        except Exception:
            self._outputs = []
            self._state_label.setText("No se pudieron enumerar las salidas de audio")
        for output in self._outputs:
            self._output_combo.addItem(output.name, output.index)
            if output.is_default and prefer_default_output:
                self._output_combo.setCurrentIndex(self._output_combo.count() - 1)
        try:
            self._devices = list_wasapi_microphones()
        except Exception:
            self._state_label.setText("No se pudieron enumerar entradas WASAPI")
            return
        for device in self._devices:
            self._device_combo.addItem(device.name, device.index)
        if not self._devices:
            self._device_combo.addItem("No hay micrófonos WASAPI disponibles", None)

    def _start_session(self) -> None:
        device_index = self._device_combo.currentData()
        direction_value = self._direction_combo.currentData()
        if device_index is None or direction_value is None:
            self._state_label.setText("Elige micrófono y dirección de traducción")
            return
        local_user_name = self._user_name_input.text().strip()
        if not local_user_name:
            self._state_label.setText("Escribe tu nombre para etiquetar el micrófono")
            return
        device = next((item for item in self._devices if item.index == device_index), None)
        if device is None:
            self._state_label.setText("El micrófono seleccionado ya no está disponible")
            return
        output_index = self._output_combo.currentData()
        output = next((item for item in self._outputs if item.index == output_index), None)
        if output is None:
            self._state_label.setText("Elige la salida de audio a capturar")
            return

        self._clear_messages()
        self._reset_audio_levels()
        self._teams_signal_reported = False
        self._degraded_sources.clear()
        self._behind_sources.clear()
        self._terminal_message = None
        self._active_local_user_name = local_user_name
        self._teams_status.setText("Teams: etiquetas acústicas experimentales")
        self._teams_detail.setText(
            "Si hay una llamada 1 a 1 abierta, los mensajes remotos llevarán el nombre del título de su ventana de Teams; si no, etiquetas acústicas pseudónimas que pueden confundir voces. El micrófono llevará el nombre indicado. Se capta todo lo que suena en la salida elegida, no solo Teams."
        )
        self._session = LiveMicrophoneSession(
            device=device,
            direction=TranslationDirection(direction_value),
            models_dir=self._models_dir,
            local_user_name=local_user_name,
            model_preloader=self._model_preloader,
            output_device=output,
            remote_participant_name=CachedCallParticipant(),
        )
        self._session.start()
        self._user_name_input.setEnabled(False)
        self._set_device_controls_enabled(False)
        self._start_button.setEnabled(False)
        self._stop_button.setEnabled(True)
        self._state_label.setText("Preparando ASR y traducción locales")

    def _stop_session(self) -> None:
        if self._session is not None:
            self._session.stop_and_discard()
        self._clear_messages()
        self._reset_audio_levels()
        self._active_local_user_name = ""
        self._user_name_input.clear()
        self._user_name_input.setEnabled(True)
        self._start_button.setEnabled(False)
        self._stop_button.setEnabled(False)
        self._state_label.setText("Deteniendo; descartando audio y mensajes temporales…")

    def _show_backlog_state(self) -> None:
        # Loss warnings (degraded sources) take precedence over delay warnings.
        if self._degraded_sources:
            return
        if not self._behind_sources:
            self._state_label.setText("Transcripción y traducción locales al día")
            return
        origin = (
            "Teams" if AudioSource.TEAMS in self._behind_sources else "El micrófono"
        )
        self._state_label.setText(
            f"{origin} va con retraso; procesando audio acumulado sin descartarlo"
        )

    def _show_preload_status(self) -> None:
        status = self._model_preloader.status if self._model_preloader is not None else None
        if status is None or status == self._shown_preload_status:
            return
        self._shown_preload_status = status
        if self._session is not None:
            return
        self._state_label.setText(
            {
                "loading": "Preparando y calentando ASR y traducción locales…",
                "ready": "Modelos locales listos; pulsa Iniciar",
                "missing": "Falta runtime NeMo, modelo ASR o modelos de traducción; consulta el README",
                "failed": "No se pudieron cargar los modelos locales",
            }[status]
        )

    def _poll_events(self) -> None:
        self._show_preload_status()
        if self._session is None:
            return
        while True:
            try:
                event: SessionEvent = self._session.events.get_nowait()
            except queue.Empty:
                break
            if event.kind == "loading_models":
                self._state_label.setText("Cargando ASR NeMo y traducción local…")
            elif event.kind == "waiting_for_audio":
                self._state_label.setText("Iniciando micrófono y captura de la salida de audio…")
            elif event.kind == "capturing_microphone":
                if not self._teams_signal_reported:
                    self._state_label.setText("Micrófono activo; esperando voz de Teams")
            elif event.kind == "capturing_teams":
                self._teams_status.setText("Teams: captura de la salida activa (todas las aplicaciones)")
                if not self._teams_signal_reported:
                    self._state_label.setText("Esperando voz de Teams")
            elif (
                event.kind == "audio_level"
                and event.source is not None
                and event.signal_rms is not None
                and event.asr_submitted is not None
            ):
                self._set_audio_level(event.source, event.signal_rms, event.asr_submitted)
            elif event.kind == "teams_signal_below_asr_gate":
                self._teams_signal_reported = True
                if AudioSource.TEAMS not in self._degraded_sources:
                    self._teams_status.setText("Teams: muestras por debajo del gate ASR")
                    self._teams_detail.setText(
                        "Babel recibe muestras de la salida capturada, pero quedan por debajo del nivel RMS y no pasan al ASR. Esto no confirma si contienen voz inteligible. Puede incluir sonido de otras aplicaciones."
                    )
                    self._state_label.setText(
                        "Muestras de Teams bajo el gate; no se envian a ASR"
                    )
            elif event.kind == "teams_signal_at_asr_gate":
                self._teams_signal_reported = True
                if AudioSource.TEAMS not in self._degraded_sources:
                    self._teams_status.setText("Teams: bloques por encima del gate ASR")
                    self._teams_detail.setText(
                        "Los bloques de Teams alcanzan el nivel RMS configurado y se envian al ASR local. El nivel no confirma voz ni una transcripcion. Las etiquetas acusticas no son nombres reales. Puede incluir sonido de otras aplicaciones."
                    )
                    self._state_label.setText("Bloques de Teams enviados al ASR local")
            elif event.kind == "hypothesis" and event.source is not None and event.hypothesis_text:
                self._upsert_hypothesis(event.source, event.hypothesis_text, event.utterance_id)
                if not self._degraded_sources and not self._behind_sources:
                    origin = "Teams" if event.source is AudioSource.TEAMS else "micrófono"
                    self._state_label.setText(f"Transcribiendo {origin}; texto provisional")
            elif (
                event.kind == "hypothesis_translation"
                and event.source is not None
                and event.translated_text
            ):
                card = self._hypothesis_cards.get(event.source)
                if card is not None and card.utterance_id == event.utterance_id:
                    card.set_translation(event.translated_text)
            elif event.kind == "remote_participant":
                self._remote_participant = event.participant_name
                remote_card = self._hypothesis_cards.get(AudioSource.TEAMS)
                if remote_card is not None:
                    remote_card.set_author(event.participant_name or "Audio de Teams")
                self._teams_status.setText(
                    f"Teams: llamada 1 a 1 con {event.participant_name} (título de la ventana de Teams)"
                    if event.participant_name
                    else "Teams: sin llamada 1 a 1 detectada; etiquetas acústicas experimentales"
                )
            elif event.kind == "audio_backlog" and event.source is not None:
                self._behind_sources.add(event.source)
                self._show_backlog_state()
            elif event.kind == "audio_backlog_cleared" and event.source is not None:
                self._behind_sources.discard(event.source)
                self._show_backlog_state()
            elif event.kind == "hypothesis_clear" and event.source is not None:
                self._remove_hypothesis(event.source, event.utterance_id)
            elif event.kind == "teams_capture_error":
                self._teams_status.setText("Teams: error al capturar la salida de audio")
                self._teams_detail.setText(
                    "No se pudo captar el audio de salida. Revisa que el dispositivo elegido siga conectado."
                )
                operation = {
                    "unsupported_platform": "usar process-loopback en este sistema",
                    "initialize_com": "inicializar COM de Windows",
                    "select_teams_process": "encontrar el proceso de Teams",
                    "activate_process_loopback": "activar process-loopback de Teams",
                    "initialize_audio_client": "configurar el cliente de audio",
                    "get_capture_service": "abrir el servicio de captura",
                    "start_capture": "iniciar la captura de Teams",
                    "read_packet_size": "leer paquetes de audio de Teams",
                    "read_audio": "leer audio capturado de Teams",
                    "release_audio_buffer": "liberar un paquete de audio de Teams",
                    "find_output_loopback": "encontrar la captura de la salida de audio para Teams",
                    "open_output_loopback": "abrir la captura de la salida de audio para Teams",
                }.get(event.failure_stage, "capturar el audio de Teams")
                code = (
                    f" (código 0x{event.failure_code:08X})"
                    if event.failure_code is not None
                    else ""
                )
                self._terminal_message = (
                    f"No se pudo {operation}{code}; sesión detenida. "
                    "Revisa la salida de audio elegida."
                )
            elif event.kind == "models_missing":
                self._terminal_message = (
                    "Falta runtime NeMo, modelo ASR o modelos de traducción; consulta el README"
                )
            elif event.kind == "capture_error":
                self._terminal_message = "Error al capturar el micrófono WASAPI"
            elif event.kind == "asr_error" and event.source is None:
                # Raised while loading models, before any source is processed.
                self._terminal_message = "Error al cargar los modelos locales; sesión detenida"
            elif event.kind == "asr_error":
                source = "Teams" if event.source is AudioSource.TEAMS else "micrófono"
                stage_message = {
                    "initialize": f"inicializar el ASR NeMo local para {source}",
                    "reinitialize": f"reiniciar el stream ASR de {source}",
                    "prepare_audio": f"preparar el audio de {source}",
                    "recognize": f"reconocer el audio de {source} con el ASR NeMo local",
                }.get(event.failure_stage, f"ejecutar el ASR local de {source}")
                if event.source is AudioSource.TEAMS:
                    self._teams_status.setText("Teams: error de ASR")
                self._terminal_message = f"Error al {stage_message}; sesión detenida"
            elif event.kind == "translation_error":
                self._terminal_message = "Error al cargar o ejecutar la traducción local"
            elif event.kind == "audio_queue_overrun":
                source = "de Teams" if event.source is AudioSource.TEAMS else "del micrófono"
                if event.source is not None:
                    self._degraded_sources.add(event.source)
                self._state_label.setText(
                    f"Audio {source} retrasado; pueden faltar algunas frases"
                )
                if event.source is AudioSource.TEAMS:
                    self._teams_status.setText("Teams: retraso por carga; captura activa")
                    self._teams_detail.setText(
                        "Para mantener la sesión al día, Babel descartó audio antiguo de la cola. "
                        "Puede faltar parte de una frase; el audio reciente continúa procesándose."
                    )
            elif event.kind == "stopped":
                self._session = None
                self._reset_audio_levels()
                self._user_name_input.clear()
                self._user_name_input.setEnabled(True)
                self._prefill_local_name()
                self._remote_participant = None
                self._set_device_controls_enabled(True)
                self._start_button.setEnabled(True)
                self._stop_button.setEnabled(False)
                self._active_local_user_name = ""
                self._clear_messages()
                if self._terminal_message:
                    self._teams_status.setText("Teams: sesión detenida")
                else:
                    self._teams_status.setText("Teams: sesión detenida; datos descartados")
                self._state_label.setText(
                    self._terminal_message or "Detenida; datos temporales descartados"
                )
                return
            elif event.kind == "message" and event.message is not None:
                self._remove_hypothesis(event.message.source, event.utterance_id)
                self._add_message(event.message)
                if (
                    event.message.source is AudioSource.TEAMS
                    and event.message.source not in self._degraded_sources
                ):
                    # Keep visible where the remote name comes from.
                    self._teams_status.setText(
                        f"Teams: llamada 1 a 1 con {self._remote_participant} "
                        "(título de la ventana de Teams); transcripción activa"
                        if self._remote_participant
                        else "Teams: transcripción y traducción locales activas"
                    )
                    if not self._degraded_sources and not self._behind_sources:
                        self._state_label.setText("Transcripción y traducción locales activas")

    def _add_message(self, message: TranscriptMessage) -> None:
        label = message.author_label
        color = self._color_for_speaker(label)
        card = MessageCard(message, color)
        insert_at = self._chat_layout.count() - 1
        for index in range(self._chat_layout.count() - 1):
            widget = self._chat_layout.itemAt(index).widget()
            if widget is None:
                continue
            # Provisional cards always stay below confirmed messages.
            if widget.objectName() == "hypothesisCard" or (
                widget.objectName() == "messageCard" and widget.timestamp > message.timestamp
            ):
                insert_at = index
                break
        self._chat_layout.insertWidget(insert_at, card)
        self._confirmed_message_count += 1
        self._message_count.setText(f"{self._confirmed_message_count} mensajes")
        self._scroll.verticalScrollBar().setValue(self._scroll.verticalScrollBar().maximum())

    def _upsert_hypothesis(
        self, source: AudioSource, text: str, utterance_id: int | None = None
    ) -> None:
        card = self._hypothesis_cards.get(source)
        if card is None:
            if source is AudioSource.LOCAL_MICROPHONE:
                author = color_key = self._active_local_user_name
            else:
                author = self._remote_participant or "Audio de Teams"
                # Same colour as that person's confirmed messages.
                color_key = self._remote_participant or "Teams"
            card = HypothesisCard(
                source, author, text, self._color_for_speaker(color_key), utterance_id
            )
            self._hypothesis_cards[source] = card
            self._chat_layout.insertWidget(self._chat_layout.count() - 1, card)
        else:
            if card.utterance_id != utterance_id:
                card.set_translation(None)  # a new emission must not show the previous translation
            card.set_text(text)
            card.utterance_id = utterance_id
        self._scroll.verticalScrollBar().setValue(self._scroll.verticalScrollBar().maximum())

    def _remove_hypothesis(self, source: AudioSource, utterance_id: int | None = None) -> None:
        card = self._hypothesis_cards.get(source)
        if card is None:
            return
        # Translation finishes after recognition moves on: keep the next emission's card.
        if utterance_id is not None and card.utterance_id is not None and card.utterance_id != utterance_id:
            return
        del self._hypothesis_cards[source]
        self._chat_layout.removeWidget(card)
        card.deleteLater()

    def _color_for_speaker(self, label: str) -> str:
        color = self._speaker_colors.get(label)
        if color is None:
            color = _SPEAKER_CARD_COLORS[len(self._speaker_colors) % len(_SPEAKER_CARD_COLORS)]
            self._speaker_colors[label] = color
        return color

    def _clear_messages(self) -> None:
        while self._chat_layout.count() > 1:
            item = self._chat_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self._message_count.setText("0 mensajes")
        self._confirmed_message_count = 0
        self._speaker_colors.clear()
        self._hypothesis_cards.clear()

    def _set_audio_level(self, source: AudioSource, rms: float, asr_submitted: bool) -> None:
        indicator = (
            self._teams_audio_level
            if source is AudioSource.TEAMS
            else self._microphone_audio_level
        )
        gate_state = "sobre gate" if rms >= MIN_VOICE_RMS else "bajo gate"
        disposition = "enviado al ASR" if asr_submitted else "omitido por gate"
        if asr_submitted and rms < MIN_VOICE_RMS:
            disposition += " (endpointing)"
        prefix = "Teams" if source is AudioSource.TEAMS else "Micrófono"
        indicator.setText(f"{prefix}: RMS {rms:.6f} · {gate_state} · {disposition}")

    def _reset_audio_levels(self) -> None:
        self._teams_audio_level.setText("Teams: sin chunk")
        self._microphone_audio_level.setText("Micrófono: sin chunk")

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt API name
        self._poll_timer.stop()
        session_stopped = True
        if self._session is not None:
            session = self._session
            session.stop_and_discard()
            session_stopped = session.wait_until_stopped(timeout=2)
            self._session = None
        if self._model_preloader is not None and session_stopped:
            # A session still unwinding may be using the shared models; the process exit frees them.
            self._model_preloader.close()
        self._user_name_input.clear()
        self._clear_messages()
        self._reset_audio_levels()
        super().closeEvent(event)


def run_app(models_dir: Path) -> None:
    application = QApplication.instance() or QApplication([])
    model_preloader = ModelPreloader(models_dir)
    model_preloader.start()
    window = MainWindow(models_dir, model_preloader=model_preloader)
    window.show()
    application.exec()
