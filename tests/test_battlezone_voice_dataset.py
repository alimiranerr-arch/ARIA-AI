import unittest

from aria.battlezone_voice.dataset import (
    VoiceDatasetError,
    VoiceDatasetRecord,
    VoiceDatasetManifest,
    validate_voice_dataset,
)


def valid_record(**overrides):
    values = {
        "asset_id": "line_001",
        "relative_path": "tr-TR/commander/line_001.wav",
        "sha256": "a" * 64,
        "speaker_id": "speaker_alpha",
        "voice_profile_id": "commander_tr",
        "language": "tr-TR",
        "duration_seconds": 2.4,
        "sample_rate_hz": 24000,
        "channels": 1,
        "audio_format": "wav",
        "split": "train",
        "consent_to_train": True,
        "consent_to_commercial_use": True,
        "license_id": "consent-form-v1",
    }
    values.update(overrides)
    return VoiceDatasetRecord(**values)


class VoiceDatasetRecordTests(unittest.TestCase):
    def test_valid_record_is_accepted(self):
        record = valid_record()
        self.assertIs(record.validate(), record)

    def test_training_consent_is_required(self):
        with self.assertRaises(VoiceDatasetError):
            valid_record(consent_to_train=False).validate()

    def test_commercial_consent_is_required(self):
        with self.assertRaises(VoiceDatasetError):
            valid_record(consent_to_commercial_use=False).validate()

    def test_invalid_hash_is_rejected(self):
        with self.assertRaises(VoiceDatasetError):
            valid_record(sha256="not-a-hash").validate()

    def test_path_traversal_is_rejected(self):
        with self.assertRaises(VoiceDatasetError):
            valid_record(relative_path="../outside.wav").validate()

    def test_absolute_path_is_rejected(self):
        with self.assertRaises(VoiceDatasetError):
            valid_record(relative_path="/tmp/voice.wav").validate()

    def test_invalid_audio_metadata_is_rejected(self):
        for changes in ({"sample_rate_hz": 4000}, {"channels": True}, {"duration_seconds": float("inf")}):
            with self.subTest(changes=changes), self.assertRaises(VoiceDatasetError):
                valid_record(**changes).validate()


class VoiceDatasetManifestTests(unittest.TestCase):
    def test_manifest_accepts_valid_records(self):
        manifest = validate_voice_dataset(
            [valid_record(), valid_record(asset_id="line_002", relative_path="tr-TR/commander/line_002.wav")],
            dataset_id="battlezone_tr",
            version="1",
        )
        self.assertEqual(len(manifest.records), 2)

    def test_duplicate_asset_ids_are_rejected(self):
        with self.assertRaises(VoiceDatasetError):
            VoiceDatasetManifest("battlezone_tr", "1", (valid_record(), valid_record(relative_path="other.wav"))).validate()

    def test_duplicate_paths_are_rejected_case_insensitively(self):
        with self.assertRaises(VoiceDatasetError):
            VoiceDatasetManifest(
                "battlezone_tr",
                "1",
                (valid_record(), valid_record(asset_id="line_002", relative_path="TR-tr/COMMANDER/LINE_001.WAV")),
            ).validate()

    def test_empty_manifest_is_rejected(self):
        with self.assertRaises(VoiceDatasetError):
            VoiceDatasetManifest("battlezone_tr", "1", ()).validate()


if __name__ == "__main__":
    unittest.main()
