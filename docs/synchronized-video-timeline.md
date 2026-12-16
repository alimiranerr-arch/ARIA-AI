# Synchronized video timeline

`training.media_timeline.align_media_timeline` combines timestamped transcript
segments with frame metadata already produced by the local media and audio intake
steps.

## Behavior
- Validates non-negative finite timestamps and required record fields.
- Associates frames whose timestamps fall inside each transcript interval.
- If there is no overlap, optionally associates the nearest frame within a
  configurable context window (2 seconds by default).
- Produces a stable chronological event list and reports frames that were not
  associated with any transcript segment.

## Important boundaries
This is deterministic timestamp bookkeeping, not multimodal understanding.
It does not inspect image pixels, infer what a speaker means, generate lessons,
execute code, download media, or train model weights. Outputs explicitly state
`interpretation_status=not_performed` and `training_status=not_approved`.
