from __future__ import annotations

import os
import queue
from datetime import datetime, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

from babel.adapters.audio.windows.output_loopback import OutputDevice
from babel.adapters.audio.windows.wasapi_microphone import InputDevice
from babel.application.live_microphone import SessionEvent
from babel.domain.types import AudioSource, TranscriptMessage, TranslationDirection
from babel.ui.main_window import MainWindow, MessageCard


class _FakeSession:
    def __init__(self, **kwargs) -> None:
        self.events: queue.Queue[SessionEvent] = queue.Queue()
        self.kwargs = kwargs
        self.started = False
        self.stopped = False

    def start(self) -> None:
        self.started = True

    def stop_and_discard(self) -> None:
        self.stopped = True

    def wait_until_stopped(self, timeout: float | None = None) -> bool:
        return True


class MainWindowStatusTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = QApplication.instance() or QApplication([])
        cls._outputs = patch(
            "babel.ui.main_window.list_wasapi_outputs",
            return_value=[
                OutputDevice(20, "Altavoces de prueba"),
                OutputDevice(21, "Auriculares de prueba", is_default=True),
            ],
        )
        cls._outputs.start()
        cls._local_name = patch("babel.ui.main_window.local_display_name", return_value=None)
        cls._local_name.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls._outputs.stop()
        cls._local_name.stop()

    def test_default_output_is_preselected_and_passed_to_the_session(self) -> None:
        window = self._window_with_microphone()
        self.assertEqual(window._output_combo.currentData(), 21)
        self._select_required_options(window)
        window._user_name_input.setText("Jaime")
        with patch("babel.ui.main_window.LiveMicrophoneSession", _FakeSession):
            window._start_session()
            session = window._session
            assert isinstance(session, _FakeSession)
            self.assertEqual(session.kwargs["output_device"].name, "Auriculares de prueba")
            self.assertFalse(window._output_combo.isEnabled())
            self.assertFalse(window._refresh_button.isEnabled())
            self.assertFalse(window._device_combo.isEnabled())
            self.assertEqual(window._device_combo.currentData(), 3)
            window._stop_session()
            session.events.put(SessionEvent("stopped"))
            window._poll_events()
            self.assertTrue(window._output_combo.isEnabled())
            self.assertTrue(window._refresh_button.isEnabled())
        self.assertIn("no solo Teams", window._teams_detail.text())
        window.close()

    def test_refresh_lists_devices_that_appear_during_a_call_and_keeps_the_selection(self) -> None:
        window = self._window_with_microphone()
        window._output_combo.setCurrentIndex(window._output_combo.findData(20))
        hands_free = OutputDevice(30, "Auriculares (Hands-Free)")
        with patch(
            "babel.ui.main_window.list_wasapi_outputs",
            return_value=[OutputDevice(20, "Altavoces de prueba"), hands_free],
        ), patch(
            "babel.ui.main_window.list_wasapi_microphones",
            return_value=[InputDevice(3, "Test mic", 1, 16000)],
        ):
            window._refresh_devices()

        names = [window._output_combo.itemText(i) for i in range(window._output_combo.count())]
        self.assertIn("Auriculares (Hands-Free)", names)
        self.assertEqual(window._output_combo.currentData(), 20)
        self.assertEqual(window._device_combo.findData(3) >= 0, True)
        window.close()

    def test_local_name_is_prefilled_from_windows_and_restored_after_stopping(self) -> None:
        with patch("babel.ui.main_window.local_display_name", return_value="Usuario de Prueba"):
            window = self._window_with_microphone()
            self.assertEqual(window._user_name_input.text(), "Usuario de Prueba")
            self._select_required_options(window)
            with patch("babel.ui.main_window.LiveMicrophoneSession", _FakeSession):
                window._start_session()
                session = window._session
                assert isinstance(session, _FakeSession)
                self.assertEqual(session.kwargs["local_user_name"], "Usuario de Prueba")
                self.assertTrue(callable(session.kwargs["remote_participant_name"]))
                window._stop_session()
                session.events.put(SessionEvent("stopped"))
                window._poll_events()
            self.assertEqual(window._user_name_input.text(), "Usuario de Prueba")
        window.close()

    def test_call_participant_names_the_remote_provisional_card_and_status(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        session.events.put(SessionEvent("remote_participant", participant_name="Lucía Martín Ruiz"))
        session.events.put(
            SessionEvent("hypothesis", source=AudioSource.TEAMS, hypothesis_text="hola", utterance_id=1)
        )
        window._poll_events()

        self.assertIn("Lucía Martín Ruiz", window._teams_status.text())
        card = window._hypothesis_cards[AudioSource.TEAMS]
        self.assertIn("Lucía Martín Ruiz", card._header.text())
        message = TranscriptMessage(
            source=AudioSource.TEAMS,
            original_text="hola",
            translated_text="hello",
            participant_name="Lucía Martín Ruiz",
        )
        session.events.put(SessionEvent("message", message=message, source=AudioSource.TEAMS, utterance_id=1))
        window._poll_events()
        self.assertIn("título de la ventana de Teams", window._teams_status.text())
        session.events.put(SessionEvent("stopped"))
        window._poll_events()
        self.assertIsNone(window._remote_participant)
        window.close()

    def test_name_arriving_after_the_remote_card_updates_its_header(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        session.events.put(
            SessionEvent("hypothesis", source=AudioSource.TEAMS, hypothesis_text="hola", utterance_id=1)
        )
        session.events.put(SessionEvent("remote_participant", participant_name="Lucía Martín Ruiz"))
        window._poll_events()

        header = window._hypothesis_cards[AudioSource.TEAMS]._header.text()
        self.assertIn("Lucía Martín Ruiz", header)
        self.assertNotIn("Audio de Teams", header)
        window._session = None
        window.close()

    def test_start_requires_an_output_device(self) -> None:
        window = self._window_with_microphone()
        self._select_required_options(window)
        window._user_name_input.setText("Jaime")
        window._output_combo.setCurrentIndex(window._output_combo.findData(None))
        with patch("babel.ui.main_window.LiveMicrophoneSession") as session_factory:
            window._start_session()
        session_factory.assert_not_called()
        self.assertIn("salida", window._state_label.text())
        window.close()

    def test_late_microphone_started_event_does_not_erase_teams_gate_state(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        session.events.put(SessionEvent("capturing_teams"))
        session.events.put(SessionEvent("teams_signal_at_asr_gate", source=AudioSource.TEAMS))
        # The two capture threads can publish their started events in either order.
        session.events.put(SessionEvent("capturing_microphone"))

        window._poll_events()

        self.assertEqual(window._teams_status.text(), "Teams: bloques por encima del gate ASR")
        self.assertEqual(
            window._state_label.text(),
            "Bloques de Teams enviados al ASR local",
        )
        self.assertNotIn("voz detectada", window._teams_detail.text().lower())
        window._session = None
        window.close()

    def test_late_microphone_started_event_does_not_erase_low_teams_gate_state(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        session.events.put(SessionEvent("capturing_teams"))
        session.events.put(SessionEvent("teams_signal_below_asr_gate", source=AudioSource.TEAMS))
        session.events.put(SessionEvent("capturing_microphone"))

        window._poll_events()

        self.assertEqual(window._teams_status.text(), "Teams: muestras por debajo del gate ASR")
        self.assertEqual(
            window._state_label.text(),
            "Muestras de Teams bajo el gate; no se envian a ASR",
        )
        self.assertNotIn("voz detectada", window._state_label.text().lower())
        window._session = None
        window.close()

    def test_asr_failure_shows_source_and_stage_when_session_stops(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        session.events.put(
            SessionEvent(
                "asr_error",
                source=AudioSource.TEAMS,
                failure_stage="recognize",
            )
        )
        session.events.put(SessionEvent("stopped"))

        window._poll_events()

        self.assertIn("Teams", window._state_label.text())
        self.assertIn("reconocer", window._state_label.text().lower())
        self.assertIn("ASR", window._state_label.text())
        window._session = None
        window.close()

    def test_teams_capture_failure_shows_safe_stage_and_hresult(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        session.events.put(
            SessionEvent(
                "teams_capture_error",
                source=AudioSource.TEAMS,
                failure_stage="read_audio",
                failure_code=0x88890010,
            )
        )
        session.events.put(SessionEvent("stopped"))

        window._poll_events()

        self.assertIn("Teams", window._state_label.text())
        self.assertIn("leer", window._state_label.text().lower())
        self.assertIn("0x88890010", window._state_label.text())
        window._session = None
        window.close()

    def test_audio_level_indicators_are_separate_and_reset_when_session_stops(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        teams_level = window.findChild(QLabel, "teamsAudioLevel")
        microphone_level = window.findChild(QLabel, "microphoneAudioLevel")

        self.assertIsNotNone(teams_level)
        self.assertIsNotNone(microphone_level)
        assert teams_level is not None and microphone_level is not None
        self.assertIn("sin chunk", teams_level.text().lower())
        self.assertIn("sin chunk", microphone_level.text().lower())

        session.events.put(
            SessionEvent(
                "audio_level",
                source=AudioSource.TEAMS,
                signal_rms=0.0,
                asr_submitted=False,
            )
        )
        window._poll_events()
        self.assertIn("0.000000", teams_level.text())
        self.assertIn("omitido", teams_level.text().lower())
        self.assertNotIn("sin chunk", teams_level.text().lower())

        session.events.put(
            SessionEvent(
                "audio_level",
                source=AudioSource.TEAMS,
                signal_rms=0.004,
                asr_submitted=False,
            )
        )
        window._poll_events()

        self.assertIn("0.004000", teams_level.text())
        self.assertIn("omitido", teams_level.text().lower())
        self.assertIn("sin chunk", microphone_level.text().lower())
        self.assertNotIn("voz detectada", teams_level.text().lower())

        session.events.put(
            SessionEvent(
                "audio_level",
                source=AudioSource.LOCAL_MICROPHONE,
                signal_rms=0.012,
                asr_submitted=True,
            )
        )
        window._poll_events()
        self.assertIn("0.012000", microphone_level.text())
        self.assertIn("ASR", microphone_level.text())
        self.assertIn("0.004000", teams_level.text())

        session.events.put(
            SessionEvent(
                "audio_level",
                source=AudioSource.TEAMS,
                signal_rms=0.004,
                asr_submitted=True,
            )
        )
        window._poll_events()
        self.assertIn("bajo gate", teams_level.text().lower())
        self.assertIn("endpointing", teams_level.text().lower())
        self.assertIn("0.012000", microphone_level.text())

        session.events.put(SessionEvent("stopped"))
        window._poll_events()
        self.assertIn("sin chunk", teams_level.text().lower())
        self.assertIn("sin chunk", microphone_level.text().lower())
        window._session = None
        window.close()

    def _window_with_microphone(self) -> MainWindow:
        with patch(
            "babel.ui.main_window.list_wasapi_microphones",
            return_value=[InputDevice(3, "Test mic", 1, 16000)],
        ):
            return MainWindow(Path(".models"))

    def _select_required_options(self, window: MainWindow) -> None:
        window._device_combo.setCurrentIndex(window._device_combo.findData(3))
        window._direction_combo.setCurrentIndex(
            window._direction_combo.findData(TranslationDirection.ENGLISH_TO_SPANISH.value)
        )

    def test_start_requires_a_session_only_local_name(self) -> None:
        window = self._window_with_microphone()
        self._select_required_options(window)
        with patch("babel.ui.main_window.LiveMicrophoneSession") as session_factory:
            window._start_session()

        session_factory.assert_not_called()
        self.assertIn("Escribe tu nombre", window._state_label.text())
        window.close()

    def test_start_passes_local_name_and_stop_clears_it(self) -> None:
        window = self._window_with_microphone()
        self._select_required_options(window)
        window._user_name_input.setText("Jaime")
        with patch("babel.ui.main_window.LiveMicrophoneSession", _FakeSession):
            window._start_session()
            session = window._session
            self.assertIsInstance(session, _FakeSession)
            assert isinstance(session, _FakeSession)
            self.assertEqual(session.kwargs["local_user_name"], "Jaime")
            self.assertTrue(session.started)
            window._set_audio_level(AudioSource.TEAMS, 0.01, True)
            window._stop_session()

        self.assertTrue(session.stopped)
        self.assertEqual(window._user_name_input.text(), "")
        self.assertIn("sin chunk", window.findChild(QLabel, "teamsAudioLevel").text().lower())
        window.close()

    def test_close_discards_session_and_clears_local_name(self) -> None:
        window = self._window_with_microphone()
        self._select_required_options(window)
        window._user_name_input.setText("Jaime")
        with patch("babel.ui.main_window.LiveMicrophoneSession", _FakeSession):
            window._start_session()
            session = window._session
            self.assertIsInstance(session, _FakeSession)
            assert isinstance(session, _FakeSession)
            window._set_audio_level(AudioSource.LOCAL_MICROPHONE, 0.01, True)
            window.close()

        self.assertTrue(session.stopped)
        self.assertEqual(window._user_name_input.text(), "")
        self.assertIn(
            "sin chunk",
            window.findChild(QLabel, "microphoneAudioLevel").text().lower(),
        )

    def test_speaker_color_is_stable_until_session_messages_are_cleared(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))

        first_color = window._color_for_speaker("Participante 1")
        self.assertEqual(window._color_for_speaker("Participante 1"), first_color)
        self.assertNotEqual(window._color_for_speaker("Participante 2"), first_color)
        window._clear_messages()
        self.assertEqual(window._color_for_speaker("Participante 1"), first_color)
        window.close()

    def test_partial_hypothesis_updates_one_card_and_final_clears_it(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        window._active_local_user_name = "Jaime"

        window._upsert_hypothesis(AudioSource.LOCAL_MICROPHONE, "hello")
        card = window._hypothesis_cards[AudioSource.LOCAL_MICROPHONE]
        window._upsert_hypothesis(AudioSource.LOCAL_MICROPHONE, "hello there")

        self.assertIs(window._hypothesis_cards[AudioSource.LOCAL_MICROPHONE], card)
        self.assertEqual(card._text.text(), "hello there")
        self.assertEqual(window._chat_layout.count(), 2)
        window._remove_hypothesis(AudioSource.LOCAL_MICROPHONE)
        window._add_message(
            TranscriptMessage(
                source=AudioSource.LOCAL_MICROPHONE,
                original_text="hello there",
                translated_text="hola",
                local_user_name="Jaime",
            )
        )
        self.assertEqual(window._chat_layout.count(), 2)
        self.assertEqual(window._message_count.text(), "1 mensajes")
        window.close()

    def test_confirming_an_emission_keeps_the_provisional_card_of_the_next_one(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        window._active_local_user_name = "Jaime"
        source = AudioSource.LOCAL_MICROPHONE
        session.events.put(SessionEvent("hypothesis", source=source, hypothesis_text="hello", utterance_id=1))
        session.events.put(SessionEvent("hypothesis", source=source, hypothesis_text="next", utterance_id=2))
        message = TranscriptMessage(
            source=source, original_text="hello there", translated_text="hola", local_user_name="Jaime"
        )
        session.events.put(SessionEvent("message", message=message, source=source, utterance_id=1))
        window._poll_events()

        card = window._hypothesis_cards.get(source)
        self.assertIsNotNone(card)
        assert card is not None
        self.assertEqual(card._text.text(), "next")
        self.assertEqual(window._message_count.text(), "1 mensajes")

        session.events.put(SessionEvent("message", message=message, source=source, utterance_id=2))
        window._poll_events()
        self.assertNotIn(source, window._hypothesis_cards)
        window._session = None
        window.close()

    def test_backlog_warning_names_the_source_and_is_withdrawn_when_it_catches_up(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        session.events.put(SessionEvent("audio_backlog", source=AudioSource.LOCAL_MICROPHONE))
        window._poll_events()
        self.assertIn("micrófono va con retraso", window._state_label.text())

        session.events.put(SessionEvent("audio_backlog_cleared", source=AudioSource.LOCAL_MICROPHONE))
        window._poll_events()
        self.assertIn("al día", window._state_label.text())
        window._session = None
        window.close()

    def test_backlog_warning_is_not_hidden_by_live_text_or_the_other_source_catching_up(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        window._active_local_user_name = "Jaime"
        session.events.put(SessionEvent("audio_backlog", source=AudioSource.TEAMS))
        session.events.put(SessionEvent("audio_backlog", source=AudioSource.LOCAL_MICROPHONE))
        session.events.put(
            SessionEvent("hypothesis", source=AudioSource.TEAMS, hypothesis_text="hi", utterance_id=1)
        )
        session.events.put(SessionEvent("audio_backlog_cleared", source=AudioSource.LOCAL_MICROPHONE))
        window._poll_events()

        self.assertIn("Teams va con retraso", window._state_label.text())
        window._session = None
        window.close()

    def test_provisional_translation_fills_only_the_card_of_its_emission(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        source = AudioSource.TEAMS
        session.events.put(SessionEvent("hypothesis", source=source, hypothesis_text="hello", utterance_id=1))
        session.events.put(
            SessionEvent("hypothesis_translation", source=source, translated_text="hola", utterance_id=1)
        )
        window._poll_events()
        card = window._hypothesis_cards[source]
        self.assertEqual(card._note.text(), "hola")
        self.assertIn("provisional", card._header.text())

        session.events.put(SessionEvent("hypothesis", source=source, hypothesis_text="next", utterance_id=2))
        session.events.put(
            SessionEvent("hypothesis_translation", source=source, translated_text="viejo", utterance_id=1)
        )
        window._poll_events()
        self.assertIn("todavía no traducida", card._note.text())
        window._session = None
        window.close()

    def test_confirmed_message_stays_above_the_provisional_card_of_the_next_emission(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        window._active_local_user_name = "Jaime"
        source = AudioSource.LOCAL_MICROPHONE
        window._upsert_hypothesis(source, "next sentence", 2)
        window._add_message(
            TranscriptMessage(source=source, original_text="first", translated_text="primera", local_user_name="Jaime")
        )

        names = [
            window._chat_layout.itemAt(index).widget().objectName()
            for index in range(window._chat_layout.count() - 1)
        ]
        self.assertEqual(names, ["messageCard", "hypothesisCard"])
        window.close()

    def test_model_load_failure_without_source_is_not_attributed_to_the_microphone(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        session = _FakeSession()
        window._session = session  # type: ignore[assignment]
        session.events.put(SessionEvent("asr_error"))
        session.events.put(SessionEvent("stopped"))
        window._poll_events()

        text = window._state_label.text()
        self.assertNotIn("micrófono", text)
        self.assertIn("modelos locales", text)
        window.close()

    def test_model_preparation_state_is_shown_before_a_session_starts(self) -> None:
        class _Preloader:
            status = "loading"

            def close(self) -> None:
                self.closed = True

        preloader = _Preloader()
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"), model_preloader=preloader)  # type: ignore[arg-type]
        window._poll_events()
        self.assertIn("Preparando", window._state_label.text())
        preloader.status = "ready"
        window._poll_events()
        self.assertIn("listos", window._state_label.text())
        window.close()
        self.assertTrue(preloader.closed)

    def test_message_card_displays_source_separately_from_speaker_label(self) -> None:
        local_message = TranscriptMessage(
            source=AudioSource.LOCAL_MICROPHONE,
            original_text="hello",
            translated_text="hola",
            local_user_name="Jaime",
        )
        remote_message = TranscriptMessage(
            source=AudioSource.TEAMS,
            original_text="hello",
            translated_text="hola",
            speaker_label="Participante 1",
        )
        local_card = MessageCard(local_message, "#edf5f8")
        remote_card = MessageCard(remote_message, "#f1eafa")
        local_header = local_card.findChild(QLabel, "messageSource")
        remote_header = remote_card.findChild(QLabel, "messageSource")

        self.assertIn("Jaime · Micrófono ·", local_header.text())
        self.assertIn("Participante 1 · Teams ·", remote_header.text())

    def test_confirmed_messages_are_inserted_in_timestamp_order(self) -> None:
        with patch("babel.ui.main_window.list_wasapi_microphones", return_value=[]):
            window = MainWindow(Path(".models"))
        later = datetime(2026, 10, 20, 12, 0, 2)
        earlier = later - timedelta(seconds=1)

        window._add_message(
            TranscriptMessage(
                source=AudioSource.LOCAL_MICROPHONE,
                original_text="later",
                translated_text="más tarde",
                local_user_name="Jaime",
                timestamp=later,
            )
        )
        window._add_message(
            TranscriptMessage(
                source=AudioSource.TEAMS,
                original_text="earlier",
                translated_text="antes",
                speaker_label="Participante 1",
                timestamp=earlier,
            )
        )

        cards = []
        for index in range(window._chat_layout.count()):
            widget = window._chat_layout.itemAt(index).widget()
            if widget is not None and widget.objectName() == "messageCard":
                cards.append(widget)
        texts = [card.findChild(QLabel, "messageOriginal").text() for card in cards]

        self.assertEqual(texts, ["earlier", "later"])
        window.close()


if __name__ == "__main__":
    unittest.main()
