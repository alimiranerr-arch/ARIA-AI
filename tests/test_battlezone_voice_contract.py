import unittest

from aria.battlezone_voice import (
    DialogueEvent,
    VoiceContractError,
    VoiceProfile,
    VoiceRegistry,
    cache_key,
)


class DialogueEventTests(unittest.TestCase):
    def setUp(self):
        self.event = DialogueEvent(
            character_id="commander_001",
            language="tr-TR",
            text="Bir sonraki emri bekleyin.",
            emotion="confident",
            intensity=0.45,
            delivery="radio",
            radio_profile="field_radio_v1",
        )

    def test_valid_event_is_accepted(self):
        self.assertIs(self.event.validate(), self.event)

    def test_empty_text_is_rejected(self):
        with self.assertRaises(VoiceContractError):
            DialogueEvent("commander_001", "tr-TR", " ").validate()

    def test_unknown_emotion_is_rejected(self):
        with self.assertRaises(VoiceContractError):
            DialogueEvent("commander_001", "tr-TR", "Ready.", emotion="furious").validate()

    def test_unknown_delivery_is_rejected(self):
        with self.assertRaises(VoiceContractError):
            DialogueEvent("commander_001", "tr-TR", "Ready.", delivery="singing").validate()

    def test_intensity_must_be_between_zero_and_one(self):
        for value in (-0.01, 1.01, True):
            with self.subTest(value=value), self.assertRaises(VoiceContractError):
                DialogueEvent("commander_001", "tr-TR", "Ready.", intensity=value).validate()

    def test_invalid_language_tag_is_rejected(self):
        with self.assertRaises(VoiceContractError):
            DialogueEvent("commander_001", "not a language", "Ready.").validate()

    def test_oversized_text_is_rejected(self):
        with self.assertRaises(VoiceContractError):
            DialogueEvent("commander_001", "en-US", "x" * 2001).validate()

    def test_control_character_is_rejected(self):
        with self.assertRaises(VoiceContractError):
            DialogueEvent("commander_001", "en-US", "hello\x00world").validate()


class VoiceRegistryTests(unittest.TestCase):
    def setUp(self):
        self.profile = VoiceProfile(
            character_id="commander_001",
            profile_id="original_voice_alpha",
            languages=("tr-TR", "en-US"),
            description="Original fictional commander voice.",
        )

    def test_register_and_query_profile(self):
        registry = VoiceRegistry([self.profile])
        self.assertTrue(registry.supports_language("commander_001", "tr-TR"))
        self.assertFalse(registry.supports_language("commander_001", "ja-JP"))
        self.assertEqual(registry.list_character_ids(), ("commander_001",))

    def test_duplicate_character_is_rejected(self):
        registry = VoiceRegistry([self.profile])
        with self.assertRaises(VoiceContractError):
            registry.register(self.profile)

    def test_unknown_character_is_rejected(self):
        with self.assertRaises(VoiceContractError):
            VoiceRegistry().get("missing_character")

    def test_duplicate_languages_are_rejected(self):
        profile = VoiceProfile("commander_002", "voice_beta", ("tr-TR", "tr-TR"))
        with self.assertRaises(VoiceContractError):
            profile.validate()


class CacheKeyTests(unittest.TestCase):
    def test_same_inputs_have_same_key(self):
        event = DialogueEvent("commander_001", "tr-TR", "Hazır olun.")
        self.assertEqual(cache_key(event, model_version="0.1"), cache_key(event, model_version="0.1"))

    def test_changed_emotion_changes_key(self):
        first = DialogueEvent("commander_001", "tr-TR", "Hazır olun.", emotion="neutral")
        second = DialogueEvent("commander_001", "tr-TR", "Hazır olun.", emotion="confident")
        self.assertNotEqual(cache_key(first, model_version="0.1"), cache_key(second, model_version="0.1"))

    def test_model_version_changes_key(self):
        event = DialogueEvent("commander_001", "tr-TR", "Hazır olun.")
        self.assertNotEqual(cache_key(event, model_version="0.1"), cache_key(event, model_version="0.2"))

    def test_empty_model_version_is_rejected(self):
        event = DialogueEvent("commander_001", "tr-TR", "Hazır olun.")
        with self.assertRaises(VoiceContractError):
            cache_key(event, model_version=" ")


if __name__ == "__main__":
    unittest.main()
