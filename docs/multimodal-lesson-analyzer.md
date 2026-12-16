# Multimodal lesson analyzer contract

This module defines a narrow interface between synchronized media evidence and a
future multimodal reasoning model.

## Current behavior
- Builds an evidence packet from timestamped frame references and transcript text.
- Returns `status=not_configured` when no analyzer adapter is supplied.
- Validates model-produced lesson drafts and requires every claim to cite known
  evidence IDs.
- Keeps all generated drafts pending review and not approved for training.

## Not implemented
There is no bundled vision-language model, no image-pixel interpretation, no
automatic lesson generation without an injected adapter, and no model training.
A fake analyzer is used only in unit tests to verify the interface contract.

## Future adapter requirements
A real adapter must be configured explicitly, document its model/version and
runtime dependencies, preserve evidence references, and pass evaluation tests
before its output can be considered reliable.
