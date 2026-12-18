# ARIA Native Media Engine — V1 foundation

## Independence rule

The media engine is ARIA-owned research code. Runtime generation must not
require a hosted inference API, a third-party generation server, or downloaded
pretrained model weights. Training data and compute may be acquired separately,
but their provenance and costs must be documented.

This milestone adds a small PyTorch DDPM image denoiser initialized from random
weights. It is a foundation for ARIA's own image model, not a finished generator.

## What exists in this milestone

- A compact convolutional U-Net denoiser conditioned on sinusoidal diffusion
  timestep embeddings.
- A linear DDPM noise schedule.
- Forward noising and an epsilon-prediction mean-squared-error training loss.
- A basic ancestral sampler.
- Unit tests for tensor shapes, odd image dimensions, gradients, schedule
  validation, and sampling behavior.

## Explicit current limitations

- The model is unconditional: it does not understand text prompts.
- The model starts with random weights and has not been trained.
- It has no image-caption data loader, optimizer/training CLI, checkpoint
  format, evaluation benchmark, or quality results yet.
- It is a low-resolution pixel-space research baseline, not a production
  high-resolution image system.
- There is no video generation model in this milestone.
- Passing unit tests would verify code behavior only, not image quality.

## Planned engineering sequence

1. Add a reviewed local image-caption dataset loader and deterministic
   train/validation/test handling. Never silently treat public images as
   training-approved.
2. Add a reproducible training command, checkpoint metadata, resume support,
   and held-out validation metrics.
3. Add text conditioning with an ARIA-owned text encoder. Train it jointly or
   from an explicitly documented ARIA-owned checkpoint; do not call a hosted
   text embedding API.
4. Establish small, measurable image-generation benchmarks before increasing
   resolution or model size.
5. Design a separate temporal diffusion architecture for video. Reuse only
   well-tested low-level utilities; do not describe image diffusion as video
   generation.

## Local research API

```python
import torch
from aria.media import ARIADiffusionProcess, ARIAImageDenoiser

model = ARIAImageDenoiser(base_channels=32)
process = ARIADiffusionProcess(timesteps=1000)

images = torch.randn(4, 3, 64, 64).clamp(-1, 1)
loss = process.training_loss(model, images)
loss.backward()
```

The example demonstrates a training step on synthetic tensors only. It does
not train a useful model or generate meaningful images. Real training must use
reviewed local image data and a reproducible experiment configuration.


## Local training pipeline

The next increment adds `training.image_dataset.ARIALocalImageDataset` and
`python -m training.train_image_diffusion`. The loader reads only a local,
reviewed JSONL split, prevents paths escaping the dataset folder, and verifies
recorded SHA-256 hashes. The CLI trains the unconditional baseline and writes
resumable checkpoints containing model, diffusion, optimizer, configuration,
manifest hash, and random-state data.

Example:

```bash
python -m training.prepare_image_data --metadata ./images/approved.jsonl --dataset-root ./images --output-dir ./images/splits
python -m training.train_image_diffusion --metadata ./images/splits/train.jsonl --dataset-root ./images --output-dir ./runs/aria-image --epochs 10
```

Captions remain provenance metadata only. They are not text-conditioning input,
so this increment does not create text-to-image capability. Training quality
has not been established by adding a training command or software tests.
