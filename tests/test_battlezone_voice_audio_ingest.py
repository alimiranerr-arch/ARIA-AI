import hashlib
import tempfile
import unittest
import wave
from pathlib import Path

from aria.battlezone_voice.audio_ingest import (
    VoiceAudioIngestError,
    inspect_wav_asset,
)
from aria.battlezone_voice.dataset import VoiceDatasetRecord


class VoiceAudioIngestTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        (self.root / "tr-TR").mkdir()
        self.audio_path = self.root / "tr-TR" / "sample.wav"
        with wave.open(str(self.audio_path), "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(8000)
            audio.writeframes(b"\\x00\\x00" * 1600)
        digest = hashlib.sha256(self.audio_path.read_bytes()).hexdigest()
        self.record = VoiceDatasetRecord(
            asset_id="sample_001",
            relative_path="tr-TR/sample.wav",
            sha256=digest,
            speaker_id="speaker_01",
            voice_profile_id="commander_tr",
            language="tr-TR",
            duration_seconds=0.2,
            sample_rate_hz=8000,
            channels=1,
            audio_format="wav",
            split="train",
            consent_to_train=True,
            consent_to_commercial_use=True,
            license_id="consent-v1",
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_valid_wav_is_inspected_and_verified(self):
        result = inspect_wav_asset(self.record, self.root)
        self.assertEqual(result.frames, 1600)
        self.assertEqual(result.sample_rate_hz, 8000)
        self.assertEqual(result.channels, 1)
        self.assertEqual(result.sha256, self.record.sha256)

    def test_hash_mismatch_is_rejected(self):
        record = VoiceDatasetRecord(**{**self.record.__dict__, "sha256": "b" * 64})
        with self.assertRaises(VoiceAudioIngestError):
            inspect_wav_asset(record, self.root)

    def test_sample_rate_mismatch_is_rejected(self):
        record = VoiceDatasetRecord(**{**self.record.__dict__, "sample_rate_hz": 16000})
        with self.assertRaises(VoiceAudioIngestError):
            inspect_wav_asset(record, self.root)

    def test_missing_file_is_rejected(self):
        record = VoiceDatasetRecord(**{**self.record.__dict__, "relative_path": "missing.wav"})
        with self.assertRaises(VoiceAudioIngestError):
            inspect_wav_asset(record, self.root)

    def test_non_wav_manifest_format_is_rejected(self):
        record = VoiceDatasetRecord(**{**self.record.__dict__, "audio_format": "flac"})
        with self.assertRaises(VoiceAudioIngestError):
            inspect_wav_asset(record, self.root)


if __name__ == "__main__":
    unittest.main()
