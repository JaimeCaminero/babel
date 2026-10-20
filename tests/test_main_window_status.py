from __future__ import annotations

import os
import queue
from datetime import datetime, timedelta
from pathlib import Path
import unittest
from unittest.mock import patch

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication, QLabel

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
