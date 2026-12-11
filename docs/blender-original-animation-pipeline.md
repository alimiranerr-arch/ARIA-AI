# ARIA original Blender animation pipeline

## Goal

Allow ARIA to turn a natural-language scene brief or an analyzed learning objective into an original, reproducible Blender scene and animation.

The intended output is not merely a written description. A completed task should provide a Blender Python script and, when the execution environment supports Blender, a generated project and preview render.

## Required inputs

- Scene purpose and intended audience.
- Objects and approximate dimensions or scale convention.
- Visual style and materials.
- Camera framing and lighting.
- Animation events and their order.
- Duration, frame rate, and output resolution.
- Physical assumptions and acceptable simplifications.

If details are missing, ARIA may choose and disclose reasonable defaults for low-risk creative tasks. It must not silently invent scientific or engineering facts.

## Scene construction stages

1. Parse brief into a structured scene specification.
2. Create a clean object hierarchy and meaningful names.
3. Generate or assemble original geometry and permitted assets.
4. Assign materials, lights, and cameras.
5. Create animation actions, keyframes, interpolation, and constraints.
6. Set timeline, frame rate, render engine, resolution, and output path.
7. Save a reproducible .blend project.
8. Render a preview and inspect for missing objects, clipping, flicker, and timing issues.
9. Revise based on measurable defects and user feedback.

## Blender Python conventions

- Use the Blender Python API matching the installed Blender version.
- Make scripts deterministic where practical.
- Avoid destructive operations outside the designated output directory.
- Do not run untrusted scripts from external sources.
- Record Blender version, script revision, render settings, and asset provenance.
- Prefer procedural materials and geometry for reproducibility.
- Keep external assets license-reviewed.

## Validation checklist

- Script starts and finishes without Python errors.
- Scene contains expected objects and named collections.
- Camera and active render settings exist.
- Animation has keyframes in the intended frame range.
- Render output exists and has expected dimensions.
- Preview frames are inspected for clipping, intersections, unintended empty frames, and inconsistent motion.
- The final report states what was rendered and what was not tested.

## Limitations

This document is a design specification. It does not mean Blender is installed in the ARIA runtime, that a .blend file has been generated, or that ARIA currently has autonomous 3D understanding. High-fidelity work depends on the scene brief, compute, Blender version, assets, and human review.
