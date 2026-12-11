# Blender Graph Editor: Learning Guide for ARIA

**Status:** curated study note; not a verified executable tutorial or approved training dataset.  
**Input reviewed:** user-provided Turkish reference titled `Yapıştırılan metin(20261211-150052).txt` (1,066 lines), describing Blender `bpy.ops.graph.*` operators. A second upload with the same 40,616-byte size appears to be a duplicate and was not processed twice.

## 1. What the Graph Editor does

Blender's Graph Editor displays animation F-curves. An F-curve maps time (frames) to a property value. Keyframes define important samples; interpolation controls the path between them; Bézier handles shape the curve's slope and easing.

A useful mental model for ARIA:
- **X axis:** time / frame.
- **Y axis:** animated property value.
- **Keyframe:** a time-value point.
- **F-curve:** the function connecting animated values.
- **Interpolation:** how values are calculated between keys.
- **Handle:** controls the tangent/slope around a Bézier key.
- **Modifier:** a non-destructive operation that changes the evaluated curve.

## 2. Operator families in the supplied reference

### Create and edit keys
- `bpy.ops.graph.click_insert`: insert a key at a specified frame and value.
- `bpy.ops.graph.keyframe_insert`: insert keys for selected, active, or visible channels.
- `bpy.ops.graph.bake_keys`: add keys between selected keys (baking sampled motion).
- `bpy.ops.graph.duplicate` / `duplicate_move`: copy selected keys, optionally moving the copies.
- `bpy.ops.graph.delete`: remove selected keys.
- `bpy.ops.graph.copy` / `paste`: copy and paste keyframes.

### Shape timing and motion
- `bpy.ops.graph.interpolation_type`: choose how a curve segment transitions between keys.
- `bpy.ops.graph.easing_type`: choose an easing style for curve segments.
- `bpy.ops.graph.ease`: arrange keys along an ease-in/ease-out shape.
- `bpy.ops.graph.breakdown`: place an in-between key relative to neighboring keys.
- `bpy.ops.graph.blend_to_neighbor`, `blend_to_default`, `blend_to_ease`, `blend_offset`: blend selected keys toward neighboring, default, eased, or offset values.
- `bpy.ops.graph.match_slope`: blend keys toward neighboring slopes.
- `bpy.ops.graph.extrapolation_type`: define behavior outside the first/last key, including constant, linear, and cyclic behavior.

### Handles and curve cleanup
- `bpy.ops.graph.handle_type`: set selected keyframe handle types.
- `bpy.ops.graph.equalize_handles`: equalize Bézier handle lengths, optionally flattening them.
- `bpy.ops.graph.smooth`: apply weighted smoothing.
- `bpy.ops.graph.gaussian_smooth` and `butterworth_smooth`: smooth curves using filters.
- `bpy.ops.graph.clean`: remove closely spaced keys.
- `bpy.ops.graph.decimate`: simplify a curve while limiting shape change.
- `bpy.ops.graph.euler_filter`: address large discontinuities in Euler rotation curves.

### Select and navigate
- `select_all`, `select_box`, `select_circle`, `select_lasso`: select keys by different methods.
- `select_column`, `select_leftright`, `select_linked`, `select_more`, `select_less`: select keys by frame, side, curve, or neighborhood.
- `frame_jump`, `keyframe_jump`, `view_all`, `view_selected`: navigate to keys or adjust the view.
- `hide`, `reveal`, `local_view`: manage curve visibility.

### Modifiers, drivers, and samples
- `fmodifier_add`, `fmodifier_copy`, `fmodifier_paste`, `fmodifier_delete`: manage F-curve modifiers.
- `driver_variables_copy` / `driver_variables_paste`: copy driver variables.
- `driver_delete_invalid`: remove invalid visible drivers.
- `keys_to_samples` / `samples_to_keys`: convert between editable keys and sampled channel data.
- `sound_to_samples`: convert sound-wave data on selected channels into samples; this is a specialized audio-animation workflow, not speech understanding.

## 3. How ARIA should reason about an animation curve

When asked to improve animation, ARIA should not blindly recommend a smoothing operator. It should:

1. Identify the animated property and the intended motion.
2. Inspect keyframe spacing, value changes, interpolation, and handle shape.
3. Decide whether the issue is timing, abrupt slope changes, overshoot, jitter, sparse keys, or unwanted looping.
4. Recommend the least destructive edit first.
5. Explain the expected visual effect and possible side effects.
6. Ask for a preview/render or before-and-after evidence when the result cannot be inferred confidently.

Examples:
- **Jitter between keys:** inspect key spacing and tangents first; consider smoothing only if the motion should genuinely be smoother.
- **Motion stops at the last key:** inspect extrapolation; constant, linear, or cyclic behavior may be appropriate depending on the desired result.
- **Too many keys:** consider cleanup/decimation, but compare the curve before and after to avoid losing important motion.
- **Robotic start/stop:** inspect interpolation and Bézier handles; easing may help when gradual acceleration/deceleration is intended.
- **Rotation suddenly flips:** inspect Euler curves and rotation representation; the Euler filter may help with discontinuities, but validate the result in the viewport.

## 4. Mini glossary

| Term | Meaning |
|---|---|
| F-curve | A time-to-value animation curve |
| Keyframe | A stored frame/value point |
| Interpolation | Rule for values between keyframes |
| Easing | Gradual acceleration or deceleration |
| Bézier handle | Controls a curve's tangent around a key |
| Extrapolation | Curve behavior beyond its keyed range |
| Decimation | Reducing key count while approximating the curve |
| F-modifier | An effect applied to an F-curve |
| Driver | A value controlled by an expression or another property |

## 5. Safety and correctness rules for ARIA

- Treat this document as conceptual reference, not proof that an operator call will work in every Blender version or editor context.
- Blender operators are context-sensitive. Before suggesting executable Python, verify the installed Blender version, active editor, selected objects/channels, and operator poll/context requirements.
- Never invent parameter names or enum values. Preserve the `bpy.ops.graph.*` identifier and verify exact arguments against the matching Blender version's API.
- Do not run destructive actions such as deleting keys or modifiers without explicit user confirmation and a recoverable project copy.
- Prefer non-destructive previews and explain what will change before applying edits.
- A translated API description may contain mistranslations or malformed defaults. The source contains examples of suspiciously translated enum labels and formatting, so identifiers and parameters require verification.

## 6. Learning exercises

1. Explain the difference between a keyframe and an F-curve.
2. Compare interpolation with extrapolation.
3. Explain when smoothing could damage intentional sharp motion.
4. Describe why decimation should be followed by a visual comparison.
5. Given a curve that should loop, explain which behavior to inspect before choosing a cyclic extrapolation mode.
6. Explain why an operator may fail when called from a script even if its name and parameters look correct.

## 7. Provenance and dataset status

This note is a short, original conceptual summary of the uploaded reference, not a verbatim copy of it. The upload's upstream source, exact Blender documentation version, and redistribution/training license have not been independently verified. Therefore:
- Keep it as a human-reviewed project reference for now.
- Do not mark it as `approved_for_training=true`.
- Before including source text or this derivative in a training corpus or distributing it, verify the upstream documentation's license, attribution requirements, and applicable terms.
- Record the exact Blender version and authoritative API URL when that verification is completed.
