# Offline audio transcription milestone

`training/audio_transcription.py` adds timestamped speech recognition for
authorized local audio:

- Accepts only mono, 16 kHz, 16-bit PCM WAV files.
- Enforces file-size and duration limits.
- Uses a pre-existing local faster-whisper model directory, CPU execution,
  and int8 computation. It does not download models.
- Emits timestamped transcript segments and detected-language metadata.
- Keeps all output in pending review with training approval disabled.

The optional runtime dependency is `faster-whisper`; it is not added to the
core requirements. Install it in the chosen environment and place a compatible
Whisper model locally before running:

```bash
python -m training.audio_transcription --input audio_16khz_mono.wav --model-dir ./models/whisper-small --output transcript.json --language en
```

This stage performs speech-to-text only. It does not understand programming
concepts, generate lessons, execute examples, or train ARIA. Transcript quality
must be reviewed, and media must be owned or authorized before processing.
