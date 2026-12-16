# Programming learning progress ledger

Each stage contains exactly two distinct programming languages and four video
slots per language. The ledger uses only URLs already present in
`data/programming_video_sources.json`; missing slots remain empty.

Each video independently tracks viewing, transcript availability, analysis,
understanding score, and evidence IDs. Adding a URL does not mean the video was
watched. Analysis cannot be marked complete without a transcript, and a video
cannot be marked reviewed without a source URL.

A language reaches `professional_100` only when all four videos are reviewed,
have transcripts and completed analysis, have understanding scores and
evidence IDs, AND the professional assessment scores exactly 100 with evidence.
This is a ledger rule, not proof by itself: evidence IDs must point to real
artifacts and independently evaluated exercises.

The ledger does not watch videos, fetch captions, analyze media, execute code,
or train model weights.
