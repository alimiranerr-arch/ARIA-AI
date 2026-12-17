# Local image and video generation

ARIA now has a modular local bridge to a ComfyUI server. It can submit API-format workflows, wait for completion, and save generated image or video artifacts.

## Requirements

- ComfyUI installed and running locally (default: http://127.0.0.1:8188).
- A compatible model and workflow already configured in ComfyUI.
- A ComfyUI workflow exported in API format.
- Python standard library only for this bridge.

This repository does not bundle model weights, install ComfyUI, or download large models. Model choice, VRAM needs, quality, and generation speed depend on the user's computer and installed workflow.

## Supported workflow patterns

- Text-to-image: image workflow with a text prompt node.
- Image-to-image: image workflow plus an image-loader node.
- Text-to-video: video workflow with a text prompt node.
- Image-to-video: video workflow plus an image-loader node.

The bridge is workflow-agnostic: it does not assume every ComfyUI installation has the same custom nodes or video model. Export the workflow in API format, then identify the node ID and input name for its positive prompt and optional image input.

## Example

    from aria.media_generation import ComfyUIMediaGenerator

    generator = ComfyUIMediaGenerator()
    workflow = load_your_comfyui_api_workflow()

    images = generator.generate_image(
        workflow,
        output_dir="data/generated",
        prompt="A quiet futuristic library, cinematic lighting",
        prompt_node_id="6",
        prompt_input_name="text",
    )

    videos = generator.generate_video(
        video_workflow,
        output_dir="data/generated",
        prompt="A gentle camera pan across a peaceful mountain valley",
        prompt_node_id="12",
    )

For image-to-image or image-to-video, also pass input_image, image_node_id, and (if needed) image_input_name.

## Safety, privacy, and limits

- The bridge accepts only a plain HTTP loopback endpoint (localhost, 127.0.0.1, or ::1); redirects and environment proxies are disabled.
- Workflow files are caller-supplied JSON. Review custom nodes and workflows before running them.
- Input images are limited to PNG/JPEG/WebP and 20 MiB. Generated files are limited to 150 MiB each.
- Only image/video output extensions are saved; output names and subfolders are validated.
- Media is sent to the local ComfyUI process only by this bridge. Do not expose the ComfyUI server to an untrusted network.
- This is a generation connector, not a trained ARIA image/video model. The model weights and generation quality come from the locally installed ComfyUI workflow.
- A graphical ARIA creation studio, progress display, prompt presets, editing timeline, and packaged one-click model setup are future work.

## API notes

The adapter uses ComfyUI's documented /prompt, /history/{prompt_id}, /upload/image, and /view HTTP routes. See the ComfyUI server route documentation:
https://github.com/Comfy-Org/docs/blob/main/development/comfyui-server/comms_routes.mdx
