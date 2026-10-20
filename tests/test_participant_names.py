from __future__ import annotations

import unittest

from babel.adapters.teams.window_titles import CachedCallParticipant, parse_call_participant
from babel.adapters.windows_user import name_from_email

CALL = "Lucía Martín Ruiz | Ejemplo Consultores SL | usuario.prueba@example.com | Microsoft Teams"
CHAT = "Chat | Lucía Martín Ruiz | Ejemplo Consultores SL | usuario.prueba@example.com | Microsoft Teams"
SELF = "Chat | Usuario de Prueba (Usted) | Ejemplo Consultores SL | usuario.prueba@example.com | Microsoft Teams"


class CallParticipantTitleTests(unittest.TestCase):
    def test_one_to_one_call_window_gives_the_other_persons_name(self) -> None:
        self.assertEqual(parse_call_participant([CHAT, CALL]), "Lucía Martín Ruiz")

    def test_section_windows_are_not_calls(self) -> None:
        self.assertIsNone(parse_call_participant([CHAT, SELF]))
        self.assertIsNone(
            parse_call_participant(["Calendario | Ejemplo Consultores SL | a@b.com | Microsoft Teams"])
        )

    def test_group_names_short_titles_and_own_name_are_rejected(self) -> None:
        self.assertIsNone(parse_call_participant(["Ana, Luis, Marta | Org | a@b.com | Microsoft Teams"]))
        self.assertIsNone(parse_call_participant(["Reunión semanal | Microsoft Teams"]))
        self.assertIsNone(parse_call_participant(["Usuario (Usted) | Org | a@b.com | Microsoft Teams"]))
        self.assertIsNone(parse_call_participant(["Lucía | Org | sin-email | Microsoft Teams"]))

    def test_two_different_call_windows_are_ambiguous(self) -> None:
        other = CALL.replace("Lucía Martín Ruiz", "Lucía Pérez")
        self.assertIsNone(parse_call_participant([CALL, other]))
        self.assertEqual(parse_call_participant([CALL, CALL]), "Lucía Martín Ruiz")

    def test_trailing_tags_are_removed_from_the_name(self) -> None:
        self.assertEqual(
            parse_call_participant([CALL.replace("Martín Ruiz", "Martín Ruiz (Externo)")]),
            "Lucía Martín Ruiz",
        )

    def test_names_are_cached_briefly_to_avoid_enumerating_windows_per_message(self) -> None:
        calls = []
        clock = [0.0]

        def titles():
            calls.append(1)
            return [CALL]

        provider = CachedCallParticipant(titles, ttl_seconds=2.0, clock=lambda: clock[0])
        self.assertEqual(provider(), "Lucía Martín Ruiz")
        provider()
        clock[0] = 2.5
        provider()
        self.assertEqual(len(calls), 2)

    def test_window_enumeration_errors_fall_back_to_no_name(self) -> None:
        def broken():
            raise OSError("no windows")

        self.assertIsNone(CachedCallParticipant(broken)())


class LocalNameTests(unittest.TestCase):
    def test_email_local_part_becomes_a_readable_name(self) -> None:
        self.assertEqual(name_from_email("usuario.prueba@example.com"), "Usuario Prueba")
        self.assertEqual(name_from_email("ana_lopez-garcia@x.es"), "Ana Lopez Garcia")
        self.assertIsNone(name_from_email("no-es-email"))


if __name__ == "__main__":
    unittest.main()
