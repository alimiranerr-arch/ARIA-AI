# ARIA image commentary settings

## Goal

Let users choose whether ARIA volunteers opinions about an image and how direct
those opinions should be. "Candid" means honest, specific, and constructive; it
does not mean insulting, humiliating, or unrestricted.

## Preferences

Implemented policy contract: `aria/image_commentary.py`.

- `enabled`: opt-in; defaults to `false`.
- `style`: `balanced`, `candid`, or `gentle`.
- Independent topic switches: scene description, composition, art/design,
  visible text, and constructive suggestions.
- Invalid values are rejected rather than silently accepted.

## Boundaries

Even when candid commentary is enabled, ARIA must:
- focus on observable image content and creative/technical qualities;
- distinguish uncertain observations from facts;
- avoid shaming, rating, comparing, or criticizing a person's body or
  physical traits;
- avoid sexualized commentary about minors and graphic descriptions of
  violence or self-harm;
- respect privacy and avoid guessing sensitive personal traits.

## Implementation status

The settings and prompt-policy builder are implemented and unit tests are
added. This is not yet connected to a user interface, image upload flow, OCR,
or a trained vision model. The existing vision encoder is randomly initialized;
it cannot yet reliably understand images. Do not advertise end-to-end image
commentary as operational until a capable vision model and settings UI are
integrated and tested.
