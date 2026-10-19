from datetime import datetime
import unittest

from babel.domain.types import AudioSource, TranscriptMessage, TranslationDirection


class TranslationDirectionTests(unittest.TestCase):
    def test_both_directions_are_explicit_and_have_no_default(self) -> None:
        directions = list(TranslationDirection)
        self.assertEqual([item.value for item in directions], ["en-es", "es-en"])
        self.assertEqual(directions[0].source_language, "en")
        self.assertEqual(directions[1].source_language, "es")


class TranscriptMessageTests(unittest.TestCase):
    def test_local_mic_is_shown_as_source_not_as_a_teams_participant(self) -> None:
        message = TranscriptMessage(
            source=AudioSource.LOCAL_MICROPHONE,
            original_text="in-memory test text",
            translated_text="texto de prueba en memoria",
            timestamp=datetime(2026, 10, 19, 10, 0, 0),
        )
        self.assertEqual(message.author_label, "Micrófono local")

    def test_local_mic_uses_session_name_when_configured(self) -> None:
        message = TranscriptMessage(
            source=AudioSource.LOCAL_MICROPHONE,
            original_text="hello",
            translated_text="hola",
            local_user_name="Jaime",
        )
        self.assertEqual(message.author_label, "Jaime")

    def test_remote_teams_message_requires_name_or_acoustic_label(self) -> None:
        with self.assertRaises(ValueError):
            TranscriptMessage(
                source=AudioSource.TEAMS,
                original_text="test",
                translated_text="prueba",
            )

    def test_remote_teams_message_uses_real_identity_field_when_present(self) -> None:
        message = TranscriptMessage(
            source=AudioSource.TEAMS,
            participant_name="Participante de prueba",
            original_text="test",
            translated_text="prueba",
        )
        self.assertEqual(message.author_label, "Participante de prueba")

    def test_remote_acoustic_label_is_distinct_from_teams_identity(self) -> None:
        message = TranscriptMessage(
            source=AudioSource.TEAMS,
            speaker_label="Participante 1",
            original_text="hello",
            translated_text="hola",
        )
        self.assertIsNone(message.participant_name)
        self.assertEqual(message.author_label, "Participante 1")


if __name__ == "__main__":
    unittest.main()
